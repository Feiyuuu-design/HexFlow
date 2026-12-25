"""Opt-in update check and verified, program-only migration."""
import os
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QMessageBox, QProgressBar
from hexflow.i18n import QLabel, QPushButton, QFileDialog, tr
from hexflow import updater


class Signals(QObject):
    result=Signal(object,object)
    progress=Signal(int)


class Task(QRunnable):
    def __init__(self, task):
        super().__init__()
        self.task=task
        self.signals=Signals()

    def run(self):
        try:
            result=self.task(self.signals.progress.emit)
            self.signals.result.emit(result,None)
        except Exception as error:
            self.signals.result.emit(None,str(error))


class WorkDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumWidth(450)
        self.busy=False
        self.layout=QVBoxLayout(self)
        self.status=QLabel("")
        self.status.setWordWrap(True)
        self.layout.addWidget(self.status)
        self.progress=QProgressBar()
        self.progress.hide()
        self.layout.addWidget(self.progress)
        self.worker=None

    def run_task(self, task, finished, measurable=False):
        self.busy=True
        self.progress.show()
        self.progress.setRange(0,100 if measurable else 0)
        self.progress.setValue(0)
        self.worker=Task(task)
        self.worker.signals.progress.connect(self.progress.setValue,Qt.ConnectionType.QueuedConnection)
        self._finished=finished
        self.worker.signals.result.connect(self._task_finished,Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(self.worker)

    @Slot(object,object)
    def _task_finished(self,result,error):
        self.busy=False
        self.progress.hide()
        self.worker=None
        self._finished(result,error)

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self,event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)


class UpdateDialog(WorkDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Software updates"))
        self.update=None
        self.staged=None
        self.status.setText(tr("Installed version: ")+updater.VERSION)
        self.info=QLabel("Program-only updates keep the offline AI model and settings. A backup of the previous program is retained.")
        self.info.setWordWrap(True)
        self.layout.addWidget(self.info)
        self.check=QPushButton("Check for updates")
        self.check.clicked.connect(self.check_now)
        self.layout.addWidget(self.check)
        self.download=QPushButton("Download update")
        self.download.clicked.connect(self.download_now)
        self.download.setEnabled(False)
        self.layout.addWidget(self.download)
        self.install=QPushButton("Install and restart")
        self.install.clicked.connect(self.install_now)
        self.install.setEnabled(False)
        self.layout.addWidget(self.install)
        self.bootstrap=QPushButton("Upgrade an existing installation…")
        self.bootstrap.clicked.connect(self.upgrade_existing)
        self.layout.addWidget(self.bootstrap)
        self.close_button=QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        self.layout.addWidget(self.close_button)
        if not getattr(sys,"frozen",False):
            self.check.setEnabled(False)
            self.bootstrap.setEnabled(False)
            self.status.setText(tr("Update installation is available in packaged builds only."))

    def toggle(self,busy):
        self.check.setEnabled(not busy)
        self.download.setEnabled(not busy and self.update is not None and self.staged is None)
        self.install.setEnabled(not busy and self.staged is not None)
        self.bootstrap.setEnabled(not busy)
        self.close_button.setEnabled(not busy)

    @Slot()
    def check_now(self):
        self.update=None
        self.staged=None
        self.toggle(True)
        self.status.setText(tr("Checking the official GitHub release…"))
        self.run_task(lambda _: updater.check_update(),self.checked)

    def checked(self,result,error):
        self.update=result
        if error:
            self.status.setText(tr("Update check failed: ")+error)
        elif result:
            self.status.setText(tr("Update available: ")+f"{result.version} · {result.size/1024**2:.1f} MiB")
        else:
            self.status.setText(tr("No newer verified program package is available."))
        self.toggle(False)

    @Slot()
    def download_now(self):
        if not self.update:
            return
        self.toggle(True)
        self.status.setText(tr("Downloading and checking SHA-256…"))
        def task(progress):
            return updater.stage_update(self.update,lambda n,total:progress(n*100//total))
        self.run_task(task,self.downloaded,measurable=True)

    def downloaded(self,result,error):
        self.staged=result
        self.status.setText(tr("Verified update ready to install.") if not error else tr("Update download failed: ")+error)
        self.toggle(False)

    @Slot()
    def install_now(self):
        if not self.staged:
            return
        parent=self.parent()
        if QMessageBox.question(self,tr("Install update"),tr("Save your work and restart HexFlow to install this verified program update?"))!=QMessageBox.StandardButton.Yes:
            return
        # Window.close() is our existing dirty-editor confirmation and serial cleanup.
        target=updater.install_root()
        if not parent.close():
            return
        try:
            updater.launch_program(self.staged,updater.current_platform(),"--upgrade-target",target,"--wait-pid",os.getpid(),"--ui-language",parent.language)
        except Exception as error:
            parent.show()
            self.status.setText(tr("Update launch failed: ")+str(error))
            return
        self.accept()

    @Slot()
    def upgrade_existing(self):
        # First-time migration for beta.1: run this small new app in a different
        # folder, then select the CLOSED old installation.
        system=updater.current_platform()
        src=updater.install_root(system)
        if system=="windows":
            target=QFileDialog.getExistingDirectory(self,tr("Select the old HexFlow folder"))
        else:
            target=QFileDialog.getExistingDirectory(self,tr("Select the old HexFlow.app"))
        if not target:
            return
        target=Path(target)
        if system=="macos" and target.suffix!=".app":
            target=target/"HexFlow.app"
        if QMessageBox.question(self,tr("Install update"),tr("Close the old HexFlow application first. Upgrade this installation without downloading the model again?")+"\n"+str(target))!=QMessageBox.StandardButton.Yes:
            return
        self.toggle(True)
        self.status.setText(tr("Installing program update; keeping previous files…"))
        self.run_task(lambda _:updater.apply_upgrade(src,target,system),lambda result,error:self.upgrade_finished(target,result,error))

    def upgrade_finished(self,target,result,error):
        self.toggle(False)
        if error:
            self.status.setText(tr("Update installation failed: ")+error)
            return
        self.status.setText(tr("Update installed. Backup: ")+str(result))
        if QMessageBox.question(self,tr("Update installed"),tr("Open the updated installation now?"))==QMessageBox.StandardButton.Yes:
            try:
                updater.launch_program(target,updater.current_platform())
                self.accept()
                self.parent().close()
            except Exception as e:
                self.status.setText(tr("Update launch failed: ")+str(e))


def run_after_restart(target,pid,language):
    from hexflow.i18n import set_language
    dialog=WorkDialog()
    dialog.setWindowTitle(tr("Install update"))
    set_language(dialog,language)
    dialog.status.setText(tr("Waiting for HexFlow to close, then installing the program update…"))
    system=updater.current_platform()
    source=updater.install_root(system)
    def work(_):
        updater.wait_for_exit(pid)
        return updater.apply_upgrade(source,Path(target),system)
    def finish(result,error):
        if error:
            QMessageBox.warning(dialog,tr("Update installation failed: "),error+ "\n"+tr("No automatic retry. Keep any backup and reinstall the small package if necessary."))
            dialog.reject()
            return
        try:
            updater.launch_program(target,system)
        except Exception as error:
            QMessageBox.warning(dialog,tr("Update launch failed: "),str(error)+"\n"+tr("Update installed. Backup: ")+str(result))
        else:
            QMessageBox.information(dialog,tr("Update installed"),tr("Update installed. Backup: ")+str(result))
        dialog.accept()
    dialog.run_task(work,finish)
    return 0 if dialog.exec()==QDialog.DialogCode.Accepted else 1
