import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    jwt_issuer: str = "adish-agent"
    jwt_audience: str = "adish-agent-api"
    rate_limit_requests: int = 10
    rate_limit_window_seconds: int = 60
    sandbox_dir: Path = Path("sandbox")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            jwt_secret=os.getenv("JWT_SECRET", ""),
            jwt_issuer=os.getenv("JWT_ISSUER", "adish-agent"),
            jwt_audience=os.getenv("JWT_AUDIENCE", "adish-agent-api"),
            rate_limit_requests=int(os.getenv("RATE_LIMIT_REQUESTS", "10")),
            rate_limit_window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
            sandbox_dir=Path(os.getenv("SANDBOX_DIR", "sandbox")),
        )

    def validate(self) -> None:
        if len(self.jwt_secret.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET must be at least 32 bytes")
        if self.rate_limit_requests < 1 or self.rate_limit_window_seconds < 1:
            raise ValueError("Rate-limit settings must be positive")
