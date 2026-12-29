"""Exercise adoption, migration and historical references in isolated local databases."""

import pytest
import test_covers as sample
import test_gallery as gallery
import test_lettering as lettering
import test_series as series
from alembic import command
from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.assets.catalog import references, register
from app.assets.models import AssetItem
from app.db import connect, migrate
from app.library.demo import seed_examples
from app.review.covers import inspect_image
from app.review.models import CoverAsset, Revision
from app.review.service import append_revision
from app.schema import migration_config
from app.writing import service
from app.writing.schemas import Selection


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as app:
        assert app.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
        yield app


def test_backfill_existing_history_and_source_only_images(tmp_path):
    engine = connect(tmp_path)
    try:
        config = migration_config()
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        seed_examples(engine)
        with Session(engine, expire_on_commit=False) as db:
            selection = Selection.model_validate(sample.CHOICE)
            service.template(db, service.prepare(db, 1, selection))
            first = db.scalars(select(Revision)).one()
            base, page, orphan = map(inspect_image, [gallery.RED, gallery.BLUE, gallery.GOLD])
            db.add_all([base, page, orphan])
            db.flush()
            rendered = inspect_image(sample.pixels())
            rendered.source_id = base.id
            db.add(rendered)
            db.flush()
            second = append_revision(db, first, image_ids=[rendered.id, page.id], title="早期排版")
            append_revision(db, second, image_ids=[page.id], title="保留一张")
            db.commit()
        # The current ORM writes newer columns. Build the fixture with its matching
        # schema, then exercise the complete upgrade from a real pre-library file.
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0013_settings")
        migrate(engine)
        with Session(engine) as db:
            rows = db.scalars(select(AssetItem)).all()
            assert {row.asset_id for row in rows} == {base.id, page.id, rendered.id}
            assert all(row.product_id == 1 and row.created_at == second.created_at for row in rows)
            assert db.get(CoverAsset, orphan.id).data == gallery.GOLD
            assert db.get(CoverAsset, base.id).data == gallery.RED
            assert db.get(CoverAsset, rendered.id).data == sample.pixels()
            refs = references(db, 1, [base.id, rendered.id, page.id])
            assert [(ref.revision, ref.position, ref.current) for ref in refs[page.id]] == [
                (3, 1, True),
                (2, 2, False),
            ]
            (original,) = refs[base.id]
            assert original.original and not original.current and original.title == "早期排版"
            assert not refs[rendered.id][0].original
    finally:
        engine.dispose()


def test_same_asset_can_be_original_and_displayed_in_different_revisions(client):
    assert sample.attach(client, gallery.RED).is_success
    assert lettering.apply(client).is_success
    assert gallery.change(client, gallery.RESTORE).is_success
    with Session(client.app.state.engine) as db:
        ids = db.scalars(select(AssetItem.asset_id).order_by(AssetItem.asset_id)).all()
        base, rendered = ids
        assert references(db, 1, []) == {}
        assert references(db, 2, ids) == {base: [], rendered: []}
        refs = references(db, 1, ids)
        assert [(r.revision, r.original, r.current) for r in refs[base]] == [
            (4, False, True),
            (3, True, False),
            (2, False, False),
        ]
        assert [r.revision for r in refs[rendered]] == [3]


def test_series_registration_reordering_and_batched_reference_read(client):
    assert series.adopt(client).is_success
    assert gallery.change(client, gallery.ORDER, order=[2, 1]).is_success
    with Session(client.app.state.engine) as db:
        ids = db.scalars(select(AssetItem.asset_id)).all()
        assert len(ids) == 4
        queries = []

        @event.listens_for(db.connection(), "before_cursor_execute")
        def capture(_conn, _cursor, sql, *_):
            queries.append(sql.lower())

        refs = references(db, 1, ids)
        assert len(queries) == 1
        assert "cover_assets.data" not in queries[0] and "revisions.body" not in queries[0]
        assert sum(ref.original for group in refs.values() for ref in group) == 4
        for current, previous in refs.values():
            assert current.run_id == previous.run_id == 1
            assert current.current and not previous.current
            assert {current.position, previous.position} == {1, 2}


def test_independent_import_idempotence_no_cross_product_adoption_and_fresh_ids(client):
    with Session(client.app.state.engine, expire_on_commit=False) as db:
        image = inspect_image(gallery.RED)
        db.add(image)
        db.flush()
        register(db, 1, [image])
        first = db.scalars(select(AssetItem)).one()
        first.name, first.category, first.version = "保留名称", "分类", 2
        db.commit()
        register(db, 1, [image])
        db.refresh(first)
        assert (first.name, first.category, first.version) == ("保留名称", "分类", 2)
        with pytest.raises(HTTPException) as missing:
            register(db, 2, [image])
        assert missing.value.status_code == 404
        rendered = inspect_image(sample.pixels())
        rendered.source_id = image.id
        db.add(rendered)
        db.flush()
        with pytest.raises(HTTPException) as wrong_source:
            register(db, 2, [rendered])
        assert wrong_source.value.status_code == 404
        db.rollback()
        assert db.scalars(select(AssetItem)).one().id == first.id
        db.delete(first)
        db.flush()
        db.delete(image)
        db.commit()
        replacement = inspect_image(gallery.BLUE)
        db.add(replacement)
        db.flush()
        register(db, 1, [replacement])
        assert db.scalars(select(AssetItem)).one().id > first.id


def test_failed_adoption_does_not_leave_orphan_items(client):
    # An outdated plan is rejected after both images and entries have been flushed.
    assert series.adopt(client, plan_version=1).status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(AssetItem.id)) is None
        assert db.scalar(select(CoverAsset.id)) is None
    assert sample.expected(client) == sample.START


@pytest.mark.parametrize("standalone", [True, False])
def test_downgrade_protects_standalone_imports_and_user_metadata(client, standalone):
    engine = client.app.state.engine
    if not standalone:
        assert sample.attach(client, gallery.RED).is_success
    with Session(engine) as db:
        if standalone:
            image = inspect_image(gallery.RED)
            db.add(image)
            db.flush()
            register(db, 1, [image])
        else:
            db.scalars(select(AssetItem)).one().category = "手动归类"
        db.commit()
    config = migration_config()
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="独立图片或自定义信息"):
            command.downgrade(config, "0013_settings")
        connection.rollback()
    with Session(engine) as db:
        item = db.scalars(select(AssetItem)).one()
        assert item.category == ("" if standalone else "手动归类")
        assert db.get(CoverAsset, item.asset_id).data == gallery.RED
