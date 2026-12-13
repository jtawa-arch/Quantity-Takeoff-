"""Disciplinas em uso no aplicativo.

O banco continua preparado para várias disciplinas (``catalog.discipline``). As
rotas mostram, alteram e exportam só as de ACTIVE; marcações das demais ficam
gravadas, fora das telas e dos totais. Para expandir, inclua a disciplina aqui.
"""
ACTIVE = ('SDAI',)


class Scope:
    def __init__(self, disciplines=ACTIVE):
        self.disciplines = tuple(disciplines)
        names = ','.join("'" + name.replace("'", "''") + "'" for name in self.disciplines)
        self.categories = f'SELECT id FROM catalog WHERE discipline IN ({names})'

    def marks(self, column='category_id'):
        """Filtro SQL: ocorrências em uso, mais as ainda sem equipamento definido."""
        return f'({column} IS NULL OR {column} IN ({self.categories}))'

    def category(self, db, id):
        """Linha do catálogo, ou None quando o equipamento não existe ou está fora de uso."""
        if not isinstance(id, str):
            return None
        return db.execute(f'SELECT * FROM catalog WHERE id=? AND id IN ({self.categories})', (id,)).fetchone()

    def ids(self, db):
        return {row['id'] for row in db.execute(self.categories)}

    def hidden(self, db, project):
        """Marcações ativas de disciplinas fora de uso: guardadas e fora dos totais."""
        return db.execute(f'''SELECT count(*) FROM marks m JOIN files f ON f.id=m.file_id
            WHERE f.project_id=? AND f.removed=0 AND m.status!='rejected'
            AND NOT {self.marks('m.category_id')}''', (project,)).fetchone()[0]
