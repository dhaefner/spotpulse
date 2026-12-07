from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


NAMING_CONVENTIONS = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Settings(BaseSettings):

    db_host: str = "localhost"
    db_port: int = 3307
    db_name: str = "spotpulse"
    db_user: str = "spotpulse"
    db_password: str

    mail_backend: Literal["smtp", "console"] = "smtp"
    smtp_host: str = "smtp.gmx.net"
    smtp_port: int = 587
    smtp_user: str
    smtp_password: str
    smtp_from: str

    entsoe_api_key: str
    entsoe_base_url: str = "https://web-api.tp.entsoe.eu/api"
    entsoe_bidding_zone: str = "10Y1001A1001A82H"

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


settings = Settings()