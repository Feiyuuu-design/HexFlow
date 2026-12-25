import hashlib
from io import BytesIO
from pathlib import Path
import os
import zipfile
import pytest
from hexflow import updater as u

def release(tag,*,digest="sha256:"+"a"*64,asset=None,url=None,draft=False,size=500,body=""):
    asset=asset or u.ASSET_NAMES["windows"]
    return dict(tag_name=tag,draft=draft,body=body,assets=[dict(name=asset,state="uploaded",size=size,digest=digest,
        browser_download_url=url or f"https://github.com/{u.REPOSITORY}/releases/download/{tag}/{asset}")])

def test_select_only_newer_official_small_packages():
    releases=[release("v0.2.0-beta.1"),release("v0.2.0-beta.2"),release("v0.2.0-beta.3"),
              release("v0.2.0-beta.4",draft=True),release("v0.2.0-beta.5",digest=None),
              release("v0.2.0-beta.6",url="https://evil.invalid/file"),release("v0.2.0-beta.7",size=u.MAX_ARCHIVE+1),
              release("v0.2.0-beta.8",asset="HexFlow-offline.zip"),release("unexpected")]
    assert u.select_update(releases,"windows",current="0.2.0-beta.2").version=="0.2.0-beta.3"
    assert u.select_update(releases,"macos") is None
    assert u.select_update([release("v0.2.0")],"windows").version=="0.2.0"
    assert u.select_update([release("v0.2.0-beta.1")],"windows") is None

def test_download_validates_hash_size_and_preserves_existing_file(tmp_path,monkeypatch):
    data=b"small signed-origin package"
    tag="v0.2.0-beta.3"
    update=u.select_update([release(tag,digest="sha256:"+hashlib.sha256(data).hexdigest(),size=len(data))],"windows",current="0.2.0-beta.2")
    monkeypatch.setattr(u,"_open",lambda *_: BytesIO(data))
    dest=tmp_path/"program.zip"
    assert u.download_update(update,dest).read_bytes()==data
    with pytest.raises(FileExistsError):
        u.download_update(update,dest)
    assert dest.read_bytes()==data
    monkeypatch.setattr(u,"_open",lambda *_: BytesIO(b"x"*len(data)))
    dest2=tmp_path/"bad.zip"
    with pytest.raises(ValueError,match="SHA-256"):
        u.download_update(update,dest2)
    assert not dest2.exists()

@pytest.mark.parametrize("name",["../oops","HexFlow/../../escaped","HexFlow/_internal/CON.txt",
    "HexFlow/_internal/evil\\path","HexFlow/ai_runtime/model.gguf","HexFlow/_internal/x:stream"])
def test_unsafe_zip_rejected(tmp_path,name):
    p=tmp_path/"bad.zip"
    with zipfile.ZipFile(p,"w") as z:
        z.writestr(name,b"x")
    with pytest.raises(ValueError):
        u.extract_update(p,tmp_path/"extract","windows")

def fixture(root,label):
    root.mkdir()
    (root/"HexFlow.exe").write_text(label)
    (root/"_internal").mkdir()
    (root/"_internal/base_library.zip").write_text(label)
    (root/"Start HexFlow.cmd").write_text(label)
    return root

def test_windows_update_preserves_model_and_user_data_and_backup(tmp_path):
    source=fixture(tmp_path/"new","new")
    target=fixture(tmp_path/"old","old")
    (target/"ai_runtime").mkdir()
    model=target/"ai_runtime/model.gguf"; model.write_bytes(b"existing model")
    user=target/"my_protocol.json";user.write_text("user data")
    backup=u.apply_upgrade(source,target,"windows")
    assert (target/"HexFlow.exe").read_text()=="new"
    assert (target/"_internal/base_library.zip").read_text()=="new"
    assert model.read_bytes()==b"existing model" and user.read_text()=="user data"
    assert (backup/"HexFlow.exe").read_text()=="old"
    assert (backup/"_internal/base_library.zip").read_text()=="old"

def test_windows_rolls_back_after_failed_swap(tmp_path):
    source=fixture(tmp_path/"new","new")
    target=fixture(tmp_path/"old","old")
    (target/"ai_runtime").mkdir()
    (target/"ai_runtime/model.gguf").write_bytes(b"existing model")
    def fail_second_new(src,dst):
        if ".hexflow-stage-" in str(src) and Path(src).name=="_internal":
            raise OSError("simulated disk failure")
        os.replace(src,dst)
    with pytest.raises(OSError,match="simulated"):
        u.apply_upgrade(source,target,"windows",replace=fail_second_new)
    assert (target/"HexFlow.exe").read_text()=="old"
    assert (target/"_internal/base_library.zip").read_text()=="old"
    assert (target/"ai_runtime/model.gguf").read_bytes()==b"existing model"

def test_refuse_same_source_and_target(tmp_path):
    source=fixture(tmp_path/"program","new")
    with pytest.raises(ValueError,match="separate folder"):
        u.apply_upgrade(source,source,"windows")

def test_realistic_package_extraction(tmp_path):
    archive=tmp_path/"program.zip"
    with zipfile.ZipFile(archive,"w") as z:
        z.writestr("HexFlow/HexFlow.exe",b"exe")
        z.writestr("HexFlow/_internal/base_library.zip",b"runtime")
    root=u.extract_update(archive,tmp_path/"extract","windows")
    assert (root/"HexFlow.exe").read_bytes()==b"exe"

def test_update_dialog_worker_delivers_background_result(monkeypatch):
    import sys,time
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication,QWidget
    from hexflow.update_dialog import UpdateDialog
    app=QApplication.instance() or QApplication([])
    parent=QWidget()
    update=u.select_update([release("v0.2.0-beta.4",body="• Better examples")],"windows")
    monkeypatch.setattr(u,"check_update",lambda:update)
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    dialog=UpdateDialog(parent)
    try:
        dialog.check.click()
        until=time.monotonic()+3
        while dialog.busy and time.monotonic()<until:
            app.processEvents()
            time.sleep(.01)
        assert not dialog.busy and dialog.download.isEnabled()
        assert "0.2.0-beta.4" in dialog.status.text()
        assert dialog.notes.toPlainText()=="• Better examples"
    finally:
        dialog.close()
        parent.close()


def test_announcement_language_and_plain_text():
    body = "<!-- HEXFLOW_NOTES_EN -->\n• New features <b>literal</b>\n<!-- /HEXFLOW_NOTES_EN -->\n<!-- HEXFLOW_NOTES_ZH -->\n• 新功能\n<!-- /HEXFLOW_NOTES_ZH -->"
    newer=u.select_update([release("v0.2.0-beta.4",body=body)],"windows")
    assert newer.release_notes == body
    assert u.announcement_text(newer.release_notes,"en")=="• New features <b>literal</b>"
    assert u.announcement_text(newer.release_notes,"zh")=="• 新功能"
    assert u.announcement_text("<script>alert(1)</script>","zh")=="<script>alert(1)</script>"
    assert u.announcement_text(None,"en")==""
    assert u.announcement_text("a"*20000,"en").endswith("…")
    assert len(u.announcement_text("a"*20000,"en"))<=u.MAX_RELEASE_NOTES+2
    assert u.select_update([release("v0.2.0-beta.3")],"windows") is None
    assert u.select_update([release("v0.2.0-beta.4",body=42)],"windows").release_notes==""


def test_update_dialog_not_now_does_not_download_or_install(monkeypatch):
    import sys
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication,QWidget,QDialog
    from hexflow.update_dialog import UpdateDialog
    from hexflow.i18n import set_language
    app=QApplication.instance() or QApplication([])
    parent=QWidget()
    set_language(parent,"zh")
    calls=[]
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    monkeypatch.setattr(u,"check_update",lambda:calls.append("check"))
    monkeypatch.setattr(u,"stage_update",lambda *_:calls.append("download"))
    monkeypatch.setattr(u,"launch_program",lambda *_:calls.append("install"))
    dialog=UpdateDialog(parent)
    try:
        assert calls==[]
        assert dialog.close_button.text()=="暂不更新"
        assert dialog.notes.isReadOnly() and "更新由你决定" in dialog.notes.toPlainText()
        body="<!-- HEXFLOW_NOTES_ZH -->新内容 <b>原文</b><!-- /HEXFLOW_NOTES_ZH -->"
        update=u.select_update([release("v0.2.0-beta.4",body=body)],"windows")
        dialog.checked(update,None)
        assert dialog.download.isEnabled() and not dialog.install.isEnabled()
        assert dialog.notes.toPlainText()=="新内容 <b>原文</b>"
        dialog.close_button.click()
        assert dialog.result()==QDialog.DialogCode.Rejected and calls==[]
    finally:
        set_language(parent,"en")
        dialog.close()
        parent.close()


def test_update_dialog_can_defer_verified_download(monkeypatch,tmp_path):
    import sys
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication,QWidget,QDialog
    from hexflow.update_dialog import UpdateDialog
    app=QApplication.instance() or QApplication([])
    parent=QWidget()
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    calls=[]
    monkeypatch.setattr(u,"launch_program",lambda *_:calls.append("install"))
    dialog=UpdateDialog(parent)
    try:
        dialog.checked(u.select_update([release("v0.2.0-beta.4")],"windows"),None)
        dialog.downloaded(tmp_path,None)
        assert dialog.install.isEnabled()
        dialog.close_button.click()
        assert dialog.result()==QDialog.DialogCode.Rejected and calls==[]
    finally:
        dialog.close()
        parent.close()
