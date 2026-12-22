from app.dbtools import SCHEMA_PATH, split_sql


def test_schema_splits_into_40_tables_and_2_triggers():
    stmts = split_sql(SCHEMA_PATH.read_text(encoding="utf-8"))
    creates = [s for s in stmts if s.upper().startswith("CREATE TABLE")]
    triggers = [s for s in stmts if s.upper().startswith("CREATE TRIGGER")]
    assert len(creates) == 40  # 39 design tables + blog_post (Extensions after design, v3.4)
    assert any(s.upper().startswith("ALTER TABLE ORDERS") for s in stmts)  # fulfillment_type summary, v3.4
    assert any(s.upper().startswith("ALTER TABLE SHOP_ORDER") for s in stmts)  # per-shop fulfillment_type, migration 002
    assert len(triggers) == 2
    assert all("$$" not in s for s in stmts)


def test_delimiter_block_is_one_statement():
    script = "CREATE TABLE a (x INT);\nDELIMITER $$\nCREATE TRIGGER t BEFORE UPDATE ON a FOR EACH ROW\nBEGIN SIGNAL SQLSTATE '45000'; END$$\nDELIMITER ;\nSELECT 1;"
    stmts = split_sql(script)
    assert stmts == [
        "CREATE TABLE a (x INT)",
        "CREATE TRIGGER t BEFORE UPDATE ON a FOR EACH ROW\nBEGIN SIGNAL SQLSTATE '45000'; END",
        "SELECT 1",
    ]
