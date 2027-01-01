"""Pemeriksa SQL berbasis pengurai (sqlglot). Lapis pertama; izin akun pembaca adalah lapis kedua."""
import sqlglot
from sqlglot import exp

from ..basisdata import SKEMA_DATA, TABEL_DATA


class SqlDitolak(ValueError):
    pass


# Node yang mengubah data, mengunci baris, atau menjalankan perintah lain, di mana pun letaknya
# (termasuk di dalam CTE, contoh: WITH x AS (DELETE ... RETURNING *) SELECT * FROM x).
_TERLARANG = (exp.DML, exp.DDL, exp.Drop, exp.Alter, exp.Command, exp.Into, exp.Lock, exp.Set, exp.Copy,
              exp.Merge, exp.TruncateTable, exp.Transaction, exp.Commit, exp.Rollback)

# Fungsi yang mengubah keadaan server, membaca berkas, atau menjalankan SQL dari teks.
_AWALAN_FUNGSI = ("pg_", "lo_", "dblink", "query_to_", "table_to_", "schema_to_", "database_to_", "cursor_to_")
_FUNGSI = {"set_config", "current_setting", "nextval", "setval", "txid_current"}


def periksa(sql: str, basis_data: str) -> None:
    """Melempar SqlDitolak kalau sql bukan tepat satu SELECT terhadap tabel yang diizinkan."""
    try:
        pohon = [p for p in sqlglot.parse(sql, read="postgres") if p is not None]
    except (sqlglot.errors.SqlglotError, RecursionError) as e:
        raise SqlDitolak(f"SQL tidak bisa diurai: {str(e).splitlines()[0]}") from e
    if len(pohon) != 1:
        raise SqlDitolak(f"Harus tepat satu perintah, ditemukan {len(pohon)}.")
    akar = pohon[0]
    if not isinstance(akar, exp.Query):
        raise SqlDitolak(f"Hanya SELECT yang diterima, bukan {akar.key.upper()}.")

    nama_cte = {c.alias_or_name.lower() for c in akar.find_all(exp.CTE)}
    for node in akar.walk():
        # exp.Query juga turunan kelas dasar tertentu di sqlglot, jadi SELECT dikecualikan secara eksplisit.
        if isinstance(node, _TERLARANG) and not isinstance(node, exp.Query):
            raise SqlDitolak(f"Perintah {node.key.upper()} tidak diizinkan.")
        if isinstance(node, exp.Func):
            nama = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if nama in _FUNGSI or nama.startswith(_AWALAN_FUNGSI):
                raise SqlDitolak(f"Fungsi {nama} tidak diizinkan.")
        if isinstance(node, exp.Table) and isinstance(node.this, exp.Identifier):
            skema, nama = node.db.lower(), node.name.lower()
            if node.catalog or (skema and skema != SKEMA_DATA[basis_data]):
                raise SqlDitolak(f"Schema {skema or node.catalog} tidak diizinkan.")
            if nama not in TABEL_DATA[basis_data] and (skema or nama not in nama_cte):
                raise SqlDitolak(f"Tabel {nama} tidak ada atau tidak diizinkan.")
