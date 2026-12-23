"""Connection settings, read from environment variables."""

import os
from typing import Self

from pydantic import BaseModel, SecretStr


class Settings(BaseModel):
    postgres_host: str
    postgres_port: int
    postgres_user: str
    postgres_password: SecretStr
    # For analyst_readonly, the user that runs SQL written by a model.
    postgres_readonly_password: SecretStr
    postgres_db: str
    qdrant_url: str
    redis_url: str
    # The file that connects us to the sandbox container.
    sandbox_socket: str

    @classmethod
    def from_env(cls) -> Self:
        """Read POSTGRES_HOST into postgres_host, and so on. Fail clearly if one is missing."""
        return cls.model_validate(
            {
                name: os.environ[name.upper()]
                for name in cls.model_fields
                if name.upper() in os.environ
            }
        )
