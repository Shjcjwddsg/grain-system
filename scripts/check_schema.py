# -*- coding: utf-8 -*-
"""校验 MySQL 建库脚本与 ORM 模型是否一致（表名、字段名）。"""
import os
import re
import sys

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, BASE)

from app.models import db, User, Device, RunRecord, AlertRecord  # noqa: E402

SQL = os.path.join(BASE, 'database', 'grain_store.sql')
text = open(SQL, encoding='utf-8').read()

sql_tables = {}
for m in re.finditer(r'CREATE TABLE\s+(\w+)\s*\((.*?)\)\s*ENGINE', text, re.S | re.I):
    name = m.group(1)
    cols = []
    for line in m.group(2).split('\n'):
        line = line.strip()
        if not line or line.upper().startswith(('PRIMARY', 'UNIQUE', 'INDEX', 'KEY', 'CONSTRAINT',
                                                 'FOREIGN', 'COMMENT', 'REFERENCES')):
            continue
        mm = re.match(r'^(\w+)\s+', line)
        if mm:
            cols.append(mm.group(1))
    sql_tables[name] = cols

print('建库脚本中的表：')
for t, c in sql_tables.items():
    print('  %-14s %d 个字段: %s' % (t, len(c), ', '.join(c)))

print('\nORM 模型对比：')
ok = True
for model in (User, Device, RunRecord, AlertRecord):
    tname = model.__tablename__
    orm_cols = [c.name for c in model.__table__.columns]
    if tname not in sql_tables:
        print('  [缺失] 脚本中没有表 %s' % tname)
        ok = False
        continue
    sql_cols = sql_tables[tname]
    missing = [c for c in orm_cols if c not in sql_cols]
    extra = [c for c in sql_cols if c not in orm_cols]
    status = 'OK ' if not missing and not extra else '差异'
    print('  [%s] %-14s ORM %d 字段 / SQL %d 字段' % (status, tname, len(orm_cols), len(sql_cols)))
    if missing:
        print('        脚本缺少字段: %s' % missing)
        ok = False
    if extra:
        print('        脚本多余字段: %s' % extra)
        ok = False

print('\n结论：%s' % ('建库脚本与 ORM 模型完全一致' if ok else '存在差异，见上'))
sys.exit(0 if ok else 1)
