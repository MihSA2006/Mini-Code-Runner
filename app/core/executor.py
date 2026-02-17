import uuid
import asyncio
import os
import shutil
import subprocess
import tempfile
from typing import Tuple, Optional
from app.db.database import create_execution, update_execution
from app.core.config import settings
from app.core.security import validate_code, truncate_output

# ──────────────────────────────────────────
# Config
# ──────────────────────────────────────────

LANGUAGE_IMAGES = {
    "python":     "python:3.11",
    "javascript": "node:20",
    "c":          "gcc",
    "cpp":        "g++",
    "java":       "openjdk:21",
}

LANGUAGE_EXTENSIONS = {
    "python":     "main.py",
    "javascript": "main.js",
    "c":          "main.c",
    "cpp":        "main.cpp",
    "java":       "main.java",
}

WORK_DIR = os.path.join(os.path.expanduser("~"), ".coderunner_tmp")


# ──────────────────────────────────────────
# Init
# ──────────────────────────────────────────

def init_work_dir():
    os.makedirs(WORK_DIR, exist_ok=True)
    print(f"📁 Dossier de travail : {WORK_DIR}")


# ──────────────────────────────────────────
# Commandes par langage
# ──────────────────────────────────────────

def _get_run_commands(language: str, code_file: str, work_dir: str) -> list:
    """Retourne les commandes shell pour compiler/exécuter."""

    if language == "python":
        return [["python3", code_file]]

    elif language == "javascript":
        return [["node", code_file]]

    elif language == "c":
        binary = os.path.join(work_dir, "main_bin")
        return [
            ["gcc", code_file, "-o", binary],
            [binary]
        ]

    elif language == "cpp":
        binary = os.path.join(work_dir, "main_bin")
        return [
            ["g++", code_file, "-o", binary],
            [binary]
        ]

    elif language == "java":
        return [
            ["javac", "-d", work_dir, code_file],
            ["java", "-cp", work_dir, "Main"]
        ]

    return []


# ──────────────────────────────────────────
# Exécution subprocess sécurisée
# ──────────────────────────────────────────

def _run_subprocess(language: str, code: str) -> Tuple[str, str, int]:
    """
    Exécute le code via subprocess avec limites strictes.
    Retourne (stdout, stderr, exit_code).
    """
    job_id   = str(uuid.uuid4()).replace("-", "")
    job_dir  = os.path.join(WORK_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    filename  = LANGUAGE_EXTENSIONS[language]
    code_file = os.path.join(job_dir, filename)

    try:
        # Écrire le code
        with open(code_file, "w", encoding="utf-8") as f:
            f.write(code)

        commands = _get_run_commands(language, code_file, job_dir)

        stdout_final = ""
        stderr_final = ""
        exit_code    = 0

        for cmd in commands:
            try:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=settings.MAX_EXECUTION_TIME,
                    cwd=job_dir,
                    env={
                        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                        "HOME": job_dir,
                        "TMPDIR": job_dir,
                    }
                )
                stdout_final += result.stdout
                stderr_final += result.stderr
                exit_code     = result.returncode

                # Si compilation échoue, stop
                if exit_code != 0 and len(commands) > 1:
                    break

            except subprocess.TimeoutExpired:
                return "", f"Timeout : exécution dépassée ({settings.MAX_EXECUTION_TIME}s)", 1

        return stdout_final, stderr_final, exit_code

    finally:
        try:
            shutil.rmtree(job_dir, ignore_errors=True)
        except Exception:
            pass


# ──────────────────────────────────────────
# execute_and_wait
# ──────────────────────────────────────────

async def execute_and_wait(code: str, language: str) -> dict:
    """Exécute et retourne le résultat directement."""

    is_safe, reason = validate_code(code, language)
    if not is_safe:
        return {
            "token":          None,
            "status":         "rejected",
            "language":       language,
            "output":         None,
            "error":          reason,
            "execution_time": None,
        }

    token = str(uuid.uuid4())
    await create_execution(token, language)

    import time
    start = time.time()

    try:
        await update_execution(token, "running")

        loop = asyncio.get_event_loop()
        stdout, stderr, exit_code = await asyncio.wait_for(
            loop.run_in_executor(None, _run_subprocess, language, code),
            timeout=settings.MAX_EXECUTION_TIME + 5
        )

        exec_time = round(time.time() - start, 3)
        status    = "done" if exit_code == 0 else "error"
        output    = truncate_output(stdout.strip()) if stdout.strip() else None
        error     = truncate_output(stderr.strip()) if stderr.strip() else None

        await update_execution(token, status, output, error)

        return {
            "token":          token,
            "status":         status,
            "language":       language,
            "output":         output,
            "error":          error,
            "execution_time": exec_time,
        }

    except asyncio.TimeoutError:
        msg = f"Timeout : exécution dépassée ({settings.MAX_EXECUTION_TIME}s)"
        await update_execution(token, "error", None, msg)
        return {
            "token":          token,
            "status":         "error",
            "language":       language,
            "output":         None,
            "error":          msg,
            "execution_time": settings.MAX_EXECUTION_TIME,
        }

    except Exception as e:
        msg = f"Erreur interne : {str(e)}"
        await update_execution(token, "error", None, msg)
        return {
            "token":          token,
            "status":         "error",
            "language":       language,
            "output":         None,
            "error":          msg,
            "execution_time": None,
        }


# ──────────────────────────────────────────
# execute_code (async, retourne token)
# ──────────────────────────────────────────

async def execute_code(code: str, language: str) -> Tuple[Optional[str], bool, Optional[str]]:
    is_safe, reason = validate_code(code, language)
    if not is_safe:
        return None, False, reason

    token = str(uuid.uuid4())
    await create_execution(token, language)
    asyncio.create_task(_execute_task(token, code, language))
    return token, True, None


async def _execute_task(token: str, code: str, language: str):
    await update_execution(token, "running")
    try:
        loop = asyncio.get_event_loop()
        stdout, stderr, exit_code = await asyncio.wait_for(
            loop.run_in_executor(None, _run_subprocess, language, code),
            timeout=settings.MAX_EXECUTION_TIME + 5
        )
        status = "done" if exit_code == 0 else "error"
        output = truncate_output(stdout.strip()) if stdout.strip() else None
        error  = truncate_output(stderr.strip()) if stderr.strip() else None
        await update_execution(token, status, output, error)
    except asyncio.TimeoutError:
        await update_execution(token, "error", None,
            f"Timeout : exécution dépassée ({settings.MAX_EXECUTION_TIME}s)")
    except Exception as e:
        await update_execution(token, "error", None, f"Erreur interne : {str(e)}")
