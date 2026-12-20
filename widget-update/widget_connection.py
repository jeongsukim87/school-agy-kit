"""Connection selector for the existing Tk shortcut bar. No credential storage."""
from pathlib import Path
import json
import threading
import subprocess
import sys
import tempfile
import time

SECONDS = 360  # allow cleanup before the kit's timeout
POLL_MS = 400


def hold(directory):
    """The kit starts this bounded task only after connecting."""
    folder = Path(directory)
    stop = folder / 'stop'
    if not folder.is_dir() or stop.exists():
        return
    end = time.monotonic() + SECONDS
    (folder / 'ready').touch()
    while folder.is_dir() and not stop.exists() and time.monotonic() < end:
        time.sleep(.25)


class Connection:
    def __init__(self, owner, frame, saved, persist, python, folder, env):
        import tkinter as tk
        self.ui = owner
        self.persist = persist
        self.python, self.folder, self.env = python, folder, env
        self.remote = saved == 'evpn'
        self.process = self.waiting = None
        self.stopping = False
        self.deadline = 0
        self.choice = tk.StringVar(value='evpn' if self.remote else 'direct')
        self.button = tk.Menubutton(frame, fg='white', font=('Malgun Gothic', 9, 'bold'),
                                    relief='flat', cursor='hand2', padx=7, pady=5)
        menu = tk.Menu(self.button, tearoff=False, font=('Malgun Gothic', 10))
        self.button.configure(menu=menu)
        self.button.pack(side='left', before=next(iter(owner.buttons.values())))
        for target in (menu, owner.m):
            for label, value in [('업무망  ·  바로 접속', 'direct'), ('업무망 밖  ·  EVPN 자동 접속', 'evpn')]:
                target.add_radiobutton(label=label, variable=self.choice, value=value,
                                       command=self.select)
            target.add_command(label='위젯의 EVPN 사용 종료', command=self.stop)
            target.add_separator()
        self.refresh()

    def refresh(self):
        label = '업무망'
        if self.remote:
            label = 'EVPN'
            if self.process:
                if self.stopping:
                    label += ' 종료 중'
                elif self.deadline:
                    m, s = divmod(max(0, int(self.deadline - time.monotonic())), 60)
                    label += f' {m}:{s:02d}'
                else:
                    label += ' 연결 중'
        self.button.configure(text=label+' ▾', bg='#80551e' if self.remote else '#285c52')

    def select(self):
        new = self.choice.get() == 'evpn'
        self.choice.set('evpn' if self.remote else 'direct')
        if new == self.remote:
            return
        if self.process or self.ui.busy or any(lock.locked() for lock in self.ui.locks.values()):
            self.ui.say('진행 중인 작업이나 위젯의 EVPN 사용을 먼저 끝내세요', '#a34923', 7000)
            return
        value = 'evpn' if new else 'direct'
        try:
            self.persist(connection_mode=value)
        except OSError:
            self.ui.say('접속 방식 저장 실패 · 기존 방식 유지', '#a34923')
            return
        self.remote = new
        self.choice.set(value)
        self.refresh()
        self.ui.say('바로가기를 누르면 EVPN에 연결합니다' if new else '업무망으로 바로 접속합니다')

    def request(self, site, cmd, text):
        if not self.remote or site == 'gdrive':
            return False
        if self.process:
            if not self.stopping and self.deadline > time.monotonic() + 30:
                return False
            self.ui.say('연결 처리 중이거나 종료가 임박했습니다', '#a34923')
            return True
        wrapper = self.folder.parent / 'run_vpn.py'
        if not wrapper.is_file():
            self.ui.say('키트에 run_vpn.py가 없습니다', '#a34923', 7000)
            return True
        try:
            self.tmp = tempfile.TemporaryDirectory(prefix='widget-mode-')
            self.directory = Path(self.tmp.name)
            self.result = {}
            args = [str(self.python), '-X', 'utf8', str(wrapper), '--minutes', '6.5', '--',
                    'python', '-X', 'utf8', str(Path(__file__).resolve()), '--hold', str(self.directory)]
            self.process = subprocess.Popen(args, cwd=str(wrapper.parent), env=self.env,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=0x08000000)
        except OSError:
            self.cleanup()
            self.ui.say('EVPN 실행 실패 · 설치 상태를 확인하세요', '#a34923', 8000)
            return True
        self.reader = threading.Thread(target=self.read_result, daemon=True)
        self.reader.start()
        self.waiting = (site, cmd, text)
        self.started = time.monotonic()
        self.refresh()
        self.ui.root.after(POLL_MS, self.poll)
        return True

    def read_result(self):
        with self.process.stdout as stream:
            for line in stream:
                if line.startswith(b'RESULT_JSON '):
                    try:
                        self.result = json.loads(line[12:])
                    except ValueError:
                        pass

    def cleanup(self):
        if getattr(self, 'tmp', None):
            try:
                self.tmp.cleanup()
            except OSError:
                pass
        self.process = self.waiting = None
        self.stopping = False
        self.deadline = 0
        self.refresh()

    def poll(self):
        if self.process.poll() is not None:
            if self.reader.is_alive():
                self.ui.root.after(POLL_MS, self.poll)
                return
            result = self.result
            self.cleanup()
            if not isinstance(result, dict) or not result or result.get('disconnected') is False:
                msg = 'EVPN 종료 여부를 직접 확인하세요'
            elif not result.get('connected') or result.get('work_exit') != 0:
                msg = 'EVPN 연결 실패 · 2-5의 사전 설정을 확인하세요'
            elif result.get('disconnected') is True:
                msg = 'EVPN 연결을 종료했습니다'
            else:
                msg = '위젯 사용 종료 · 기존 EVPN 연결 상태를 확인하세요'
            self.ui.say(msg, '#80551e', 9000)
            return
        now = time.monotonic()
        pending = None
        if not self.stopping:
            if self.waiting and (self.directory / 'ready').exists():
                self.deadline = now + SECONDS
                pending, self.waiting = self.waiting, None
            elif (self.deadline and now >= self.deadline) or (self.waiting and now-self.started > 150):
                self.stop()
        self.refresh()
        self.ui.root.after(POLL_MS, self.poll)
        if pending:
            self.ui.click(*pending)

    def stop(self):
        if not self.process:
            self.ui.say('위젯에서 시작한 EVPN 작업이 없습니다')
            return
        try:
            (self.directory / 'stop').touch()
        except OSError:
            self.ui.say('EVPN 종료 여부를 직접 확인하세요', '#a34923')
            return
        self.waiting = None
        self.stopping = True
        self.refresh()

    def quit(self):
        if self.ui.busy:
            self.ui.say('진행 중인 작업이 끝난 뒤 닫아 주세요')
            return
        if self.process:
            if not self.stopping:
                self.stop()
            self.ui.root.after(POLL_MS, self.quit)
        else:
            self.ui.root.destroy()


if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--hold':
    hold(sys.argv[2])
