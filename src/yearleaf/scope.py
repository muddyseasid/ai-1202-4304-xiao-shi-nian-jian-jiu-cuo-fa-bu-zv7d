"""卷次与院系作用域。

处理边界：检索先按查询的目标卷次和院系圈定候选，再建倒排。
别的卷次或院系增删勘误只推进发布版号，不改变目标卷次内的名次与回执计数。
索引版本签名只覆盖本卷本院系的切片，因此只有该切片的增删会让旧索引失效。
"""

from .primitives import fingerprint, stable


def scope_of(facts):
    return facts.get('volume'), facts.get('part')


def in_scope(row, scope):
    page = row['fields']
    return (page.get('volume'), page.get('part')) == scope


def scope_signature(rows, scope):
    volume, part = scope
    members = [rows[reference] for reference in sorted(rows)
               if in_scope(rows[reference],scope)]
    return fingerprint(stable({'volume': volume, 'part': part, 'rows': members}))
