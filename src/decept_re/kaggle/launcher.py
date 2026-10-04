"""Verify identity, then run read-only Kaggle commands in an isolated child."""

import argparse
import os
import subprocess
import sys
import tempfile
import requests
from kagglesdk.kaggle_env import KaggleEnv, get_endpoint
from ..env import Credentials, SetupError, load_credentials
from ..paths import credentials_file, project_root

READ_ONLY = {
    ("kernels", "list"),
    ("kernels", "status"),
    ("kernels", "files"),
    ("kernels", "output"),
    ("kernels", "pull"),
    ("datasets", "list"),
    ("datasets", "files"),
    ("datasets", "download"),
}


def verify_identity(credentials: Credentials, timeout: float) -> str:
    # This is the same introspection RPC used by the pinned official client.
    endpoint = get_endpoint(KaggleEnv.PROD) + "/v1/security.OAuthService/IntrospectToken"
    try:
        with requests.Session() as session:
            # Ignore inherited proxy/netrc authentication and environment endpoints.
            session.trust_env = False
            response = session.post(
                endpoint,
                json={"token": credentials.token},
                headers={"Authorization": "Bearer " + credentials.token},
                timeout=timeout,
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise SetupError(
                    f"Token verification failed (HTTP {response.status_code}); no command ran."
                )
            result = response.json()
    except (requests.RequestException, ValueError):
        # Provider exceptions/response bodies may contain request credentials.
        raise SetupError(
            "Token verification could not complete; no command ran. Check connection/token and retry."
        ) from None
    if not isinstance(result, dict) or result.get("active") is not True:
        raise SetupError("Project token is inactive or invalid; no command ran.")
    username = result.get("username")
    if not isinstance(username, str) or username.casefold() != credentials.username.casefold():
        raise SetupError("Token account does not match KAGGLE_USERNAME; no command ran.")
    return username


def child_environment(credentials: Credentials, empty_home: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith("KAGGLE_")
        and k.upper()
        not in {
            "HOME",
            "USERPROFILE",
            "HOMEDRIVE",
            "HOMEPATH",
            "XDG_CONFIG_HOME",
            "PYTHONPATH",
            "PYTHONHOME",
        }
    }
    # Both legacy config and OAuth/token-file fallbacks see an empty temporary home.
    env.update(
        {
            "HOME": empty_home,
            "USERPROFILE": empty_home,
            "XDG_CONFIG_HOME": empty_home,
            "KAGGLE_CONFIG_DIR": empty_home,
            "KAGGLE_API_ENVIRONMENT": "PROD",
            "KAGGLE_API_TOKEN": credentials.token,
            "KAGGLE_USERNAME": credentials.username,
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


def check_command(command: list[str]) -> None:
    if command in (["--help"], ["--version"]):
        return
    if len(command) < 2 or tuple(command[:2]) not in READ_ONLY:
        raise SetupError(
            "Only read-only commands are enabled. Uploads/runs require the quota launch protocol."
        )
    if any(arg in {"--debug", "--verbose"} for arg in command):
        raise SetupError("Verbose/debug output is disabled to protect credentials.")


def run_cli(credentials: Credentials, command: list[str]) -> int:
    with tempfile.TemporaryDirectory(prefix="decept-re-kaggle-") as home:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "kaggle", *command],
                cwd=project_root(),
                env=child_environment(credentials, home),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError:
            raise SetupError("Could not start Kaggle; use the project .venv interpreter.") from None
        # Never forward the token even if the upstream client prints it in an error.
        for output, stream in [(result.stdout, sys.stdout), (result.stderr, sys.stderr)]:
            stream.write(output.replace(credentials.token, "[REDACTED]"))
        return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-account", action="store_true", help="Verify identity only; no notebook runs"
    )
    parser.add_argument(
        "--cpu-smoke",
        action="store_true",
        help="Upload private code and run the strictly CPU-only validation",
    )
    parser.add_argument(
        "--timeout", type=float, default=30, help="Identity request timeout in seconds"
    )
    parser.add_argument(
        "command", nargs=argparse.REMAINDER, help="Read-only Kaggle command after --"
    )
    args = parser.parse_args(argv)
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    try:
        if not 0 < args.timeout <= 120:
            raise SetupError("Timeout must be greater than zero and at most 120 seconds.")
        if (
            (args.verify_account or args.cpu_smoke)
            and command
            or args.verify_account
            and args.cpu_smoke
        ):
            raise SetupError("Use --verify-account alone or supply a read-only command.")
        if not args.verify_account and not args.cpu_smoke:
            check_command(command)
        credentials = load_credentials(credentials_file())
        username = verify_identity(credentials, args.timeout)
        print(f"Verified Kaggle account: {username}", flush=True)
        if args.verify_account:
            return 0
        if args.cpu_smoke:
            from .cpu import run_cpu

            return run_cpu(credentials)
        return run_cli(credentials, command)
    except SetupError as error:
        print(str(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled; global credentials were not changed.", file=sys.stderr)
        return 130
    except Exception:
        # No traceback/exception details: third-party messages can expose secrets.
        print("Launcher failed safely; check the environment and retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
