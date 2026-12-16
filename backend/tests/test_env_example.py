"""照 .env.example 新装的系统必须能启动，端口与实际使用的一致"""
from pathlib import Path

from dotenv import dotenv_values

from app.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"
BACKEND_PORT = Settings.model_fields["API_PORT"].default


def test_backend_can_load_the_example():
    loaded = Settings(_env_file=ENV_EXAMPLE)
    assert loaded.JWT_EXPIRES_IN == Settings.model_fields["JWT_EXPIRES_IN"].default


def test_ports_match_the_real_backend_port():
    values = dotenv_values(ENV_EXAMPLE, encoding="utf-8")
    assert values["API_PORT"] == str(BACKEND_PORT)
    assert f":{BACKEND_PORT}/" in values["VITE_API_BASE_URL"]
