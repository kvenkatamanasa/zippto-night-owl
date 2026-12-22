"""Run sql/01_answers.sql block by block; write outputs/answers.json and outputs/answer_table.md"""
import duckdb, json, pathlib, re
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect()
import os; os.chdir(ROOT)
con.execute(open('sql/00_setup.sql').read())
txt = open('sql/01_answers.sql').read()
blocks = re.split(r'^-- @(Q\d+) ', txt, flags=re.M)[1:]
res = {}; md = ["| # | Question | Answer | Query |", "|---|---|---|---|"]
for qid, body in zip(blocks[::2], blocks[1::2]):
    title, _, sql = body.partition('\n')
    df = con.execute(sql).df()
    res[qid] = dict(title=title.strip(), rows=json.loads(df.to_json(orient='records')), sql=sql.strip())
    print(qid, title.strip()); print(df.to_string(index=False)); print()
json.dump(res, open('outputs/answers.json', 'w'), indent=1)
