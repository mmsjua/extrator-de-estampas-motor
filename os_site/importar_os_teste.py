"""Importa uma cópia de OS para um banco SQLite LOCAL de testes.

Uso:
 python os_site/importar_os_teste.py copia_os.json /caminho/isolado/os-teste.sqlite

O arquivo JSON deve conter {"stores":[],"users":[],"orders":[],"payments":[]}.
NUNCA conecta ao banco original. Não executa importação automaticamente.
"""
import json
import sqlite3
import sys
from pathlib import Path

FIELDS = {
 "stores": ("id", "name", "logo"),
 "users": ("id", "name", "password", "store_id", "role"),
 "orders": ("id", "store_id", "attendant", "client", "phone", "created", "delivery", "product", "collar", "sleeve", "sizes", "notes", "art", "total", "method"),
 "payments": ("id", "order_id", "amount", "created"),
}
DDL = {
 "stores": "CREATE TABLE stores(id INTEGER PRIMARY KEY,name TEXT,logo TEXT)",
 "users": "CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT,password TEXT,store_id INTEGER,role TEXT)",
 "orders": "CREATE TABLE orders(id INTEGER PRIMARY KEY,store_id INTEGER,attendant TEXT,client TEXT,phone TEXT,created TEXT,delivery TEXT,product TEXT,collar TEXT,sleeve TEXT,sizes TEXT,notes TEXT,art TEXT,total TEXT,method TEXT)",
 "payments": "CREATE TABLE payments(id INTEGER PRIMARY KEY,order_id INTEGER,amount TEXT,created TEXT)",
}

def main():
 if len(sys.argv)!=3:
  raise SystemExit("Uso: python importar_os_teste.py copia_os.json banco-local-novo.sqlite")
 source=Path(sys.argv[1]).resolve()
 target=Path(sys.argv[2]).resolve()
 if not source.is_file() or source.suffix.lower()!=".json":
  raise SystemExit("Arquivo JSON de cópia não encontrado")
 if target.exists() or target.suffix.lower() not in (".sqlite", ".db"):
  raise SystemExit("Destino deve ser um NOVO arquivo .sqlite ou .db (não pode existir)")
 if source==target:
  raise SystemExit("Origem e destino não podem ser iguais")
 data=json.loads(source.read_text(encoding="utf-8"))
 if not isinstance(data,dict) or any(not isinstance(data.get(k),list) for k in FIELDS):
  raise SystemExit("Cópia inválida: stores, users, orders e payments devem ser listas")
 for table,rows in data.items():
  if table not in FIELDS: continue
  if any(not isinstance(row,dict) or any(k not in FIELDS[table] for k in row) for row in rows):
   raise SystemExit("Campo inválido em "+table)
 target.parent.mkdir(parents=True,exist_ok=True)
 try:
  with sqlite3.connect(target) as conn:
   for table,fields in FIELDS.items():
    conn.execute(DDL[table])
    placeholders=",".join("?" for _ in fields)
    columns=",".join(fields)
    conn.executemany(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
                     [tuple(row.get(k) for k in fields) for row in data[table]])
   conn.commit()
 except Exception:
  target.unlink(missing_ok=True)
  raise
 print("Cópia local criada:",target)
 for table in FIELDS: print(table, len(data[table]))
 print("ATENÇÃO: cópia contém dados sensíveis; proteja o arquivo e não o publique no GitHub.")

if __name__=="__main__": main()
