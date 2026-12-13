"""스티커 간격 정돈(core.gap_tidy)과 칸마다 순서대로 칼선(gui.gap_tidy_ui) 점검 -- 2026-12-08.

일러스트레이터 없이 도는 부분만: 결과 읽기, 사본 이름, 칸 좌표 바꾸기, 스크립트 만들기, 칸 순서대로 돌리기."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:  # 테스트 환경에 tkinter가 없으면 가짜 모듈로(실제 화면은 띄우지 않는다)
    import customtkinter  # noqa: F401
except Exception:  # noqa: BLE001
    sys.modules["customtkinter"] = types.ModuleType("customtkinter")

from core import gap_tidy as g  # noqa: E402
from gui.gap_tidy_ui import GapTidyMixin  # noqa: E402


def test_parse_ok_result():
    text = "\n".join([
        "OK", "MOVED 16", "NOFIT 0", "HEAD 간격·여백 2mm 기준 / 칸 밖이라 제외 1개",
        "CELL 85.0 85.5 400.25 560 16", "CELL 400.25 85.5 715 560 12",
        "LINE 칸1: 스티커 16개, 가까운 쌍 9쌍 -> 16개 옮김", "LINE 칸2: 스티커 12개, 가까운 쌍 0쌍 -> 그대로",
    ])
    r = g.parse_result(text, "x_간격정돈.ai")
    assert r.ok and r.moved == 16 and r.nofit == 0
    assert r.cells_pt == [(85.0, 85.5, 400.25, 560.0), (400.25, 85.5, 715.0, 560.0)]
    assert r.cell_counts == [16, 12]
    assert len(r.lines) == 2 and r.head.startswith("간격")


def test_parse_errors():
    r = g.parse_result("ERR 색이 칠해진 도안 규격 칸(사각형)을 찾지 못했습니다.")
    assert not r.ok and "도안 규격" in r.error and not r.no_app
    r = g.parse_result("NOAPP 클래스가 등록되지 않았습니다")
    assert not r.ok and r.no_app
    assert not g.parse_result("").ok


def test_default_out_path_numbers(tmp_path):
    src = tmp_path / "폼파일.ai"
    src.write_bytes(b"x")
    first = g.default_out_path(str(src))
    assert os.path.basename(first) == "폼파일_간격정돈.ai"
    open(first, "wb").close()
    assert os.path.basename(g.default_out_path(str(src))) == "폼파일_간격정돈_2.ai"


def test_build_jsx_fills_paths_and_gap():
    js = g.build_jsx("C:\\폴더\\폼파일.ai", "C:\\폴더\\폼파일_간격정돈.ai", 2)
    assert "%(src)s" not in js and "%(out)s" not in js and "%(mm)s" not in js
    assert "MM = 2.0" in js
    assert "function gapCompute(" in js and "function planGrid(" in js
    assert "%(res)s" in js  # 결과 파일 경로는 run_jsx가 채운다


def test_cells_pt_to_px_whole_page():
    # 페이지를 통째로 그린 경우: 1px = 72/300 pt
    pl = {"x0_pt": 0.0, "y0_pt": 0.0, "pt_per_px": 72.0 / 300.0}
    cells = g.cells_pt_to_px([(72, 72, 144, 216)], pl, (5000, 5000))
    assert cells == [(300, 300, 600, 900)]


def test_cells_pt_to_px_offset_and_clip():
    # 심긴 이미지가 대지 (10, 20)pt부터, 1px = 0.5pt. 이미지 밖은 잘라 내고, 전혀 안 겹치는 칸은 뺀다.
    pl = {"x0_pt": 10.0, "y0_pt": 20.0, "pt_per_px": 0.5}
    cells = g.cells_pt_to_px([(0, 20, 60, 70), (900, 900, 950, 950)], pl, (100, 100))
    assert cells == [(0, 0, 100, 100)]


class _FakeApp(GapTidyMixin):
    """칸 순서대로 돌리기만 확인하는 가짜 앱."""

    def __init__(self, fail_cell=None):
        self._gap_init_state()
        self._accumulated = []
        self.calls = []
        self.finished = None
        self.none_called = False
        self.fail_cell = fail_cell
        self.statuses = []
        self.status = types.SimpleNamespace(set=self.statuses.append)

    def after(self, _ms, fn, *a):
        fn(*a)

    def _friendly_error_text(self, s):
        return s

    def _run_auto_detect_and_add_all(self, path, finish=True):
        assert finish is False
        cell = self._real_grid_cells_px[0]
        assert len(self._real_grid_cells_px) == 1  # 한 번에 한 칸만
        self.calls.append(cell)
        if cell == self.fail_cell:
            raise RuntimeError("메모리 부족")
        self._accumulated.append(cell)
        return {"added": 1, "n_total": 2, "errors": ["조각 하나 실패"] if cell[0] == 100 else [], "suspicious": []}

    def _finish_auto_add(self, path, start, added, n_total, errors, suspicious):
        self.finished = (start, added, n_total, list(errors))

    def _on_auto_detect_none(self):
        self.none_called = True


def test_cells_run_one_by_one_in_order_and_skip_failed():
    cells = [(0, 0, 90, 90), (100, 0, 190, 90), (200, 0, 290, 90)]
    app = _FakeApp(fail_cell=cells[1])
    app._real_grid_cells_px = list(cells)
    app._seq_cells_mode = True
    app._run_auto_dispatch("sheet.png")
    assert app.calls == cells                      # 순서대로 모든 칸
    assert app._real_grid_cells_px == cells        # 끝나면 칸 목록 되돌림
    start, added, n_total, errors = app.finished
    assert start == 0 and added == 2 and n_total == 4
    assert errors == ["2번째 칸: 메모리 부족"]       # 실패한 칸은 건너뛰고 알림
    assert any("칸 3/3" in s for s in app.statuses)


def test_dispatch_keeps_old_path_when_not_sequential():
    app = _FakeApp()
    app._real_grid_cells_px = [(0, 0, 9, 9), (10, 0, 19, 9)]
    seen = []
    app._run_auto_detect_and_add_all = lambda path, finish=True: seen.append(finish)
    app._run_auto_dispatch("sheet.png")
    assert seen == [True]


def test_open_path_resets_sequential_mode():
    app = _FakeApp()
    app._seq_cells_mode = True
    app._gap_on_open_path(None)
    assert app._seq_cells_mode is False and app._tidy_pending is None
