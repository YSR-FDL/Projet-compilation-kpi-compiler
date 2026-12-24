"""Contrat partagé : configuration de connexion à la base de données.

Utilisé par : explorer (étape 1) et executor (étape 6).
"""
import os
from enum import Enum

from dotenv import load_dotenv
from pydantic import BaseModel, Field


class Dialect(str, Enum):
    """Les SGBD supportés par le projet."""
    POSTGRES = "postgresql"
    ORACLE = "oracle"
    MYSQL = "mysql"

class DbConfig(BaseModel):
    """Paramètres de connexion à la base de données."""
    dialect: Dialect
    host: str = "localhost"
    port: int = Field(gt=0, lt=65536)
    database: str
    username: str
    password: str = Field(repr=False)

    @classmethod
    def from_env(cls) -> "DbConfig":
        """Construit la configuration à partir des variables d'environnement."""
        load_dotenv()
        return cls(
            dialect=os.environ["DB_DIALECT"],
            host=os.getenv("DB_HOST", "localhost"),
            port=os.environ["DB_PORT"],
            database=os.environ["DB_NAME"],
            username=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
        )
