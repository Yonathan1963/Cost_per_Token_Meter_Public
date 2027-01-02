"""Migration creates no account, a rollback is only reported when the server confirmed it, the API creates the operator."""
import asyncio
import dataclasses

import pytest


def _operators(cur):
    cur.execute("SELECT principal_id FROM principal WHERE principal_id = 'bootstrap-operator'")
    return cur.fetchall()


def test_rollback_is_acknowledged_for_its_own_error_only(database):
    from ctm import db
    error = RuntimeError("body")
    work = db.tx()
    with pytest.raises(RuntimeError), work as cur:
        cur.execute("INSERT INTO site (site_id, name) VALUES ('rollback-proof', 'x')")
        raise error
    assert work.rollback_for is error
    with db.tx() as cur:
        cur.execute("SELECT 1 FROM site WHERE site_id = 'rollback-proof'")
        assert cur.fetchone() is None
    done = db.tx()
    with done:
        pass
    assert done.rollback_for is None


def test_lost_connection_acknowledges_nothing(database):
    from ctm import db
    work = db.tx()
    with pytest.raises(RuntimeError), work as cur:
        cur.connection.close()
        raise RuntimeError("body")
    assert work.rollback_for is None


def test_migrate_creates_no_operator_and_the_api_waits_for_the_schema(database, monkeypatch):
    from ctm import cli, db
    from ctm.api import main
    monkeypatch.setattr(main, "settings", dataclasses.replace(main.settings, bootstrap_token="first-operator-token"))
    with db.tx() as cur:
        cur.execute("UPDATE principal SET disabled = true WHERE role = 'operator'")
        cur.execute("DELETE FROM principal WHERE principal_id = 'bootstrap-operator'")
    assert cli.main(["migrate"]) == 0
    with db.tx() as cur:
        assert _operators(cur) == []
    calls, create = [], main.seed.bootstrap

    def after_two_failures(cur, token):
        calls.append(token)
        if len(calls) < 3:
            raise RuntimeError("schema missing")
        create(cur, token)

    monkeypatch.setattr(main.seed, "bootstrap", after_two_failures)
    asyncio.run(main._first_operator(0))
    assert len(calls) == 3
    with db.tx() as cur:
        assert len(_operators(cur)) == 1
