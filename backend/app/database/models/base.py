"""Shared SQL types for the DRM workspace."""

from sqlalchemy import BigInteger, DateTime, Integer, LargeBinary, SmallInteger, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_bin", "mysql_engine": "InnoDB"}
ID = BigInteger().with_variant(Integer(), "sqlite")
FLAG = SmallInteger().with_variant(mysql.TINYINT(), "mysql")
INSTANT = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
DOCUMENT = Text().with_variant(mysql.LONGTEXT(), "mysql")
FILE_BYTES = LargeBinary().with_variant(mysql.LONGBLOB(), "mysql")
