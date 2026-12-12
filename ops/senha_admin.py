"""Troca a senha do console no .env da VPS usando a imagem local do backend."""
import argparse
import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
PASSWORD_KEY = re.compile(rb"^[ \t]*(?:export[ \t]+)?ADMIN_PASSWORD(?:_HASH)?[ \t]*(?:[:=]|$)")


def change_password(env_file, image):
    if env_file.is_symlink():
        raise ValueError("O .env é um link simbólico. Atualize a senha no arquivo de origem.")
    original = env_file.read_bytes()
    password = getpass.getpass("Nova senha do administrador: ")
    if len(password) < 6 or len(password.encode()) > 72:
        raise ValueError("Use ao menos 6 caracteres e no máximo 72 bytes UTF-8.")
    if password != getpass.getpass("Confirme a nova senha: "):
        raise ValueError("As senhas são diferentes.")
    digest = subprocess.check_output(
        ["docker", "run", "--rm", "--pull=never", "--network=none", "--read-only", "-i",
         "--entrypoint", "python", image, "-c",
         "import bcrypt,sys; print(bcrypt.hashpw(sys.stdin.buffer.read(), bcrypt.gensalt()).decode())"],
        input=password.encode(),
    ).strip()
    if not re.fullmatch(rb"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}", digest):
        raise ValueError("A imagem retornou um hash bcrypt inválido.")

    content = b"".join(line for line in original.splitlines(keepends=True) if not PASSWORD_KEY.match(line))
    if content and not content.endswith(b"\n"):
        content += b"\n"
    content += b"ADMIN_PASSWORD_HASH='" + digest + b"'\n"
    fd, name = tempfile.mkstemp(dir=env_file.parent, prefix=".env.")
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        if env_file.read_bytes() != original:
            raise ValueError("O .env mudou durante a troca. Execute novamente.")
        os.replace(temporary, env_file)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("imagem", help="Nome da imagem local do backend, por exemplo meu-portfolio-backend:latest.")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.exit(1, "Execute a troca em um terminal interativo da VPS.\n")
    try:
        change_password(ENV_FILE, args.imagem)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Falha ao configurar a senha: {exc}\n")
    print("Senha configurada no .env. Aplique a mudança com docker compose up -d.")
