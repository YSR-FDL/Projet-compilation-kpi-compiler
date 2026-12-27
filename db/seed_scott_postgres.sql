-- Base de test : schéma SCOTT (EMP / DEPT) adapté à PostgreSQL
-- Résultat attendu pour « masse salariale par département » :
--   ACCOUNTING 8750 | RESEARCH 10875 | SALES 9400

DROP TABLE IF EXISTS emp;
DROP TABLE IF EXISTS dept;

CREATE TABLE dept (
    deptno INTEGER PRIMARY KEY,
    dname  VARCHAR(14),
    loc    VARCHAR(13)
);

CREATE TABLE emp (
    empno    INTEGER PRIMARY KEY,
    ename    VARCHAR(10),
    job      VARCHAR(9),
    mgr      INTEGER,
    hiredate DATE,
    sal      NUMERIC(7, 2),
    comm     NUMERIC(7, 2),
    deptno   INTEGER REFERENCES dept (deptno)
);

COMMENT ON TABLE emp IS 'Employés de l''entreprise';
COMMENT ON COLUMN emp.sal IS 'Salaire mensuel';
COMMENT ON COLUMN emp.comm IS 'Commission sur les ventes';
COMMENT ON TABLE dept IS 'Départements de l''entreprise';

INSERT INTO dept VALUES
    (10, 'ACCOUNTING', 'NEW YORK'),
    (20, 'RESEARCH',   'DALLAS'),
    (30, 'SALES',      'CHICAGO'),
    (40, 'OPERATIONS', 'BOSTON');

INSERT INTO emp VALUES
    (7369, 'SMITH',  'CLERK',     7902, '1980-12-17',  800, NULL, 20),
    (7499, 'ALLEN',  'SALESMAN',  7698, '1981-02-20', 1600,  300, 30),
    (7521, 'WARD',   'SALESMAN',  7698, '1981-02-22', 1250,  500, 30),
    (7566, 'JONES',  'MANAGER',   7839, '1981-04-02', 2975, NULL, 20),
    (7654, 'MARTIN', 'SALESMAN',  7698, '1981-09-28', 1250, 1400, 30),
    (7698, 'BLAKE',  'MANAGER',   7839, '1981-05-01', 2850, NULL, 30),
    (7782, 'CLARK',  'MANAGER',   7839, '1981-06-09', 2450, NULL, 10),
    (7788, 'SCOTT',  'ANALYST',   7566, '1987-04-19', 3000, NULL, 20),
    (7839, 'KING',   'PRESIDENT', NULL, '1981-11-17', 5000, NULL, 10),
    (7844, 'TURNER', 'SALESMAN',  7698, '1981-09-08', 1500,    0, 30),
    (7876, 'ADAMS',  'CLERK',     7788, '1987-05-23', 1100, NULL, 20),
    (7900, 'JAMES',  'CLERK',     7698, '1981-12-03',  950, NULL, 30),
    (7902, 'FORD',   'ANALYST',   7566, '1981-12-03', 3000, NULL, 20),
    (7934, 'MILLER', 'CLERK',     7782, '1982-01-23', 1300, NULL, 10);
