-- Base de suivi d'apprentissage de DB Learning AI (données fictives). SQLite 3.37 ou plus récent.
-- notions (1) ---- (0,N) exercices (1) ---- (0,N) tentatives
-- STRICT : SQLite refuse une valeur du mauvais type, ce qu'il accepte par défaut.

CREATE TABLE notions (
    id_notion  INTEGER PRIMARY KEY,
    nom        TEXT NOT NULL UNIQUE,
    chapitre   TEXT NOT NULL,
    niveau     TEXT NOT NULL CHECK (niveau IN ('debutant', 'intermediaire', 'avance'))
) STRICT;

CREATE TABLE exercices (
    id_exercice INTEGER PRIMARY KEY,
    id_notion   INTEGER NOT NULL REFERENCES notions (id_notion),
    titre       TEXT NOT NULL UNIQUE,
    type        TEXT NOT NULL CHECK (type IN ('qcm', 'requete_sql', 'modelisation')),
    difficulte  INTEGER NOT NULL CHECK (difficulte BETWEEN 1 AND 3)
) STRICT;

CREATE TABLE tentatives (
    id_tentative   INTEGER PRIMARY KEY,
    id_exercice    INTEGER NOT NULL REFERENCES exercices (id_exercice),
    code_etudiant  TEXT NOT NULL CHECK (code_etudiant GLOB 'E0[1-8]'),
    date_tentative TEXT NOT NULL CHECK (date_tentative IS date(date_tentative, '+0 days')),  -- AAAA-MM-JJ, date réelle
    score          REAL NOT NULL CHECK (score BETWEEN 0 AND 20),
    duree_min      INTEGER NOT NULL CHECK (duree_min > 0)
) STRICT;

-- Les jointures passent par les clés étrangères, que SQLite n'indexe pas de lui-même.
CREATE INDEX idx_exercices_notion ON exercices (id_notion);
CREATE INDEX idx_tentatives_exercice ON tentatives (id_exercice);
