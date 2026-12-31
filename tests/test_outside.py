import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import browser
import yorha

KEY = "sign-in-key"
PAGE = "http://localhost:3000/chart?a=1&b=$(date)"
BRAVE = "[Desktop Entry]\nExec=brave %U\n[Desktop Action new-private-window]\nExec=brave --incognito\n"


class OutsideTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        for name in ("bin", "run/yorha", "run/yorha-2b", "data/applications"):
            (self.folder / name).mkdir(parents=True)
        for name in ("xdg-open", "brave"):
            self.program(name, f'printf "%s\\n" "$@" > "{self.folder}/{name}.args"')
        self.program("xdg-settings", "echo brave-browser.desktop")
        self.program("herdr-app", f'while read -r line; do printf "%s\\n" "$line"; done < "{self.folder}/spaces"')
        self.program("terminal-browser", f'while read -r line; do printf "%s\\n" "$line"; done < "{self.folder}/browsers"')
        self.desktop_file(BRAVE)
        for change in (
                patch.dict(os.environ, HC_TERMINAL_ID="t1", CODEX_THREAD_ID="", PATH=str(self.folder / "bin"),
                           XDG_RUNTIME_DIR=str(self.folder / "run"), XDG_DATA_HOME=str(self.folder / "data"),
                           XDG_DATA_DIRS=str(self.folder / "none")),
                patch.object(browser, "BROWSER", self.folder / "bin/terminal-browser")):
            change.start()
            self.addCleanup(change.stop)
        terminals = [{"terminal": f"t{n}", "pane": f"p{n}"} for n in (1, 2, 3)]
        (self.folder / "spaces").write_text(json.dumps({"spaces": [{"machine": None, "tabs": [{"terminals": terminals}]}]}) + "\n")
        for terminal in ("t2", "t3"):
            browser.tty_file(terminal).write_text("/dev/pts/" + terminal[1:])

    def program(self, name, script):
        path = self.folder / "bin" / name
        path.write_text("#!/bin/sh\n" + script + "\n")
        path.chmod(0o755)

    def desktop_file(self, content):
        (self.folder / "data/applications/brave-browser.desktop").write_text(content)

    def browser_pane(self, number, *addresses, active=0):
        return {"key": f"b{number}", "tty": f"/dev/pts/{number}", "tabs": [
            {"id": i, "url": address, "title": "Page", "active": i == active} for i, address in enumerate(addresses)]}

    def outside(self, *panes, window=False):
        (self.folder / "browsers").write_text(json.dumps({"browsers": panes}) + "\n")
        said = io.StringIO()
        with (patch.object(sys, "argv", ["yorha", "outside", *(["--window"] if window else [])]),
              contextlib.redirect_stdout(said), contextlib.redirect_stderr(said)):
            yorha.main()
        return said.getvalue()

    def refused(self, *panes, window=False):
        with self.assertRaises((OSError, ValueError)) as refusal:
            self.outside(*panes, window=window)
        self.assertIsNone(self.received_by("xdg-open"))
        self.assertIsNone(self.received_by("brave"))
        return str(refusal.exception)

    def received_by(self, program):
        path = self.folder / f"{program}.args"
        return path.read_text().splitlines() if path.exists() else None

    @contextlib.contextmanager
    def console(self, *links):
        with socket.socket(socket.AF_UNIX) as console:
            console.bind(str(self.folder / "run/yorha-2b/console.sock"))
            console.listen()

            def answer():
                for link in links:
                    with console.accept()[0] as caller:
                        caller.recv(64)
                        caller.sendall(link.encode() + b"\n")

            thread = threading.Thread(target=answer, daemon=True)
            thread.start()
            yield
            thread.join(5)
            self.assertFalse(thread.is_alive(), "The console was not asked for a link")
        (self.folder / "run/yorha-2b/console.sock").unlink()

    def test_the_page_opens_in_the_default_browser(self):
        self.assertEqual(self.outside(self.browser_pane(2, PAGE)), "")
        self.assertEqual(self.received_by("xdg-open"), [PAGE])
        self.assertIsNone(self.received_by("brave"))

    def test_the_page_opens_in_a_new_window_of_the_default_browser(self):
        self.assertEqual(self.outside(self.browser_pane(2, PAGE), window=True), "")
        self.assertEqual(self.received_by("brave"), ["--new-window", PAGE])
        self.assertIsNone(self.received_by("xdg-open"))

    def test_a_new_window_keeps_the_arguments_that_the_browser_starts_with(self):
        self.desktop_file('[Desktop Entry]\nName=100% Brave\nExec=brave "--profile=My work" @@u %U @@ %c\n')
        self.outside(self.browser_pane(2, PAGE), window=True)
        self.assertEqual(self.received_by("brave"), ["--profile=My work", "@@u", "--new-window", PAGE, "@@"])

    def test_an_unknown_default_browser_opens_the_page_normally_and_says_so(self):
        def no_answer():
            self.program("xdg-settings", "exit 2")

        for unknown in (lambda: self.desktop_file("[Desktop Entry]\nName=Brave\n"),
                        lambda: self.desktop_file("no desktop file"),
                        lambda: self.desktop_file('[Desktop Entry]\nExec="brave\n'),
                        lambda: self.desktop_file("[Desktop Entry]\nExec=\n"),
                        (self.folder / "data/applications/brave-browser.desktop").unlink,
                        no_answer, (self.folder / "bin/xdg-settings").unlink):
            unknown()
            with self.subTest():
                said = self.outside(self.browser_pane(2, PAGE), window=True)
                self.assertIn("Opened it normally", said)
                self.assertNotIn("localhost", said)
                self.assertEqual(self.received_by("xdg-open"), [PAGE])
                (self.folder / "xdg-open.args").unlink()

    def test_a_browser_that_stays_open_does_not_hold_the_command(self):
        self.program("xdg-open", "exec /bin/sleep 5")
        with patch.object(browser, "LAUNCH_SECONDS", 0.05), warnings.catch_warnings(action="ignore", category=ResourceWarning):
            self.assertEqual(self.outside(self.browser_pane(2, PAGE)), "")

    def test_a_failed_launch_is_reported_without_the_address(self):
        self.program("xdg-open", 'echo "$@"; echo "$@" >&2; exit 4')
        said = self.refused(self.browser_pane(2, "http://localhost:3000/?key=" + KEY))
        self.assertIn("did not open", said)
        self.assertNotIn(KEY, said)

    def test_no_browser_in_this_tab_opens_nothing(self):
        for panes in ((), (self.browser_pane(9, PAGE),)):
            with self.subTest(panes):
                self.assertIn("No browser in this Herdr tab", self.refused(*panes))

    def test_only_the_active_page_opens(self):
        self.outside(self.browser_pane(2, "http://localhost:1/", PAGE, active=1))
        self.assertEqual(self.received_by("xdg-open"), [PAGE])

    def test_no_active_page_is_not_guessed(self):
        said = self.refused(self.browser_pane(2, "http://localhost:1/", PAGE, active=None))
        self.assertIn("which page", said)

    def test_several_browsers_are_not_guessed(self):
        said = self.refused(self.browser_pane(2, "http://localhost:1/"), self.browser_pane(3, PAGE))
        self.assertIn("several browsers", said)

    def test_the_browser_in_the_calling_terminal_comes_first(self):
        with patch.dict(os.environ, HC_TERMINAL_ID="t3"):
            self.outside(self.browser_pane(2, "http://localhost:1/"), self.browser_pane(3, PAGE))
        self.assertEqual(self.received_by("xdg-open"), [PAGE])

    def test_the_console_gets_a_fresh_link_with_its_own_background(self):
        fresh = "http://127.0.0.1:50123/sign-in?key=fresh"
        for window, program, expected in ((False, "xdg-open", [fresh]), (True, "brave", ["--new-window", fresh])):
            with self.subTest(program), self.console(fresh):
                self.outside(self.browser_pane(2, f"http://127.0.0.1:50123/?key={KEY}&see-through"), window=window)
                self.assertEqual(self.received_by(program), expected)

    def test_another_local_page_is_not_taken_for_the_console(self):
        page = "http://127.0.0.1:3000/?see-through"
        with self.console("http://127.0.0.1:50123/sign-in?key=fresh"):
            self.outside(self.browser_pane(2, page))
        self.assertEqual(self.received_by("xdg-open"), [page])

    def test_a_console_that_no_longer_answers_is_named_and_its_address_stays_private(self):
        with self.console("http://127.0.0.1:50123/sign-in?key=first"):
            browser.state_page()
        said = self.refused(self.browser_pane(2, "http://127.0.0.1:50123/?key=" + KEY))
        self.assertIn("console did not answer", said)
        self.assertNotIn(KEY, said)

    def test_a_page_that_could_be_the_console_is_not_passed_on_while_the_console_is_silent(self):
        with self.console(""):
            said = self.refused(self.browser_pane(2, "http://127.0.0.1:50123/?key=" + KEY))
        self.assertIn("console did not answer", said)
        self.assertNotIn(KEY, said)

    def test_a_console_that_moved_to_another_port_still_gets_a_fresh_link(self):
        moved = "http://127.0.0.1:50999/sign-in?key=fresh"
        with self.console("http://127.0.0.1:50123/sign-in?key=first", moved):
            browser.state_page()
            self.outside(self.browser_pane(2, "http://127.0.0.1:50123/?see-through"))
        self.assertEqual(self.received_by("xdg-open"), [moved])

    def test_a_stopped_console_holds_back_only_its_own_page(self):
        with self.console("http://127.0.0.1:50123/sign-in?key=first"):
            browser.state_page()
        with socket.socket(socket.AF_UNIX) as stopped:
            stopped.bind(str(self.folder / "run/yorha-2b/console.sock"))
        page = "http://127.0.0.1:3000/"
        self.outside(self.browser_pane(2, page))
        self.assertEqual(self.received_by("xdg-open"), [page])
        (self.folder / "xdg-open.args").unlink()
        self.assertIn("console did not answer", self.refused(self.browser_pane(2, "http://127.0.0.1:50123/")))

    def test_the_browser_of_the_attached_terminal_comes_first(self):
        attached = {terminal: "p" for terminal in ("t1", "t2", "t3")}
        with (patch.dict(os.environ, HC_TERMINAL_ID="t2"),
              patch.object(browser, "terminal_map", return_value=("t3", attached))):
            self.outside(self.browser_pane(2, "http://localhost:1/"), self.browser_pane(3, PAGE))
        self.assertEqual(self.received_by("xdg-open"), [PAGE])

    def test_a_local_visual_keeps_its_parameters_and_place(self):
        page = self.folder / "chart.html"
        page.write_text("<title>Chart</title>")
        self.outside(self.browser_pane(2, page.as_uri() + "?dataset=second&see-through&b=1#slide3"))
        self.assertEqual(self.received_by("xdg-open"), [page.as_uri() + "?dataset=second&b=1#slide3"])

    def test_the_browser_runs_on_its_own_and_prints_nothing_here(self):
        with patch.object(browser.subprocess, "Popen", wraps=browser.subprocess.Popen) as started:
            browser.launch(["xdg-open", PAGE])
        options = started.call_args.kwargs
        self.assertTrue(options["start_new_session"])
        self.assertEqual({options[stream] for stream in ("stdin", "stdout", "stderr")}, {browser.subprocess.DEVNULL})

    def test_a_local_page_opens_without_a_console(self):
        self.outside(self.browser_pane(2, "http://127.0.0.1:3000/"))
        self.assertEqual(self.received_by("xdg-open"), ["http://127.0.0.1:3000/"])

    def test_the_read_only_page_opens_with_its_own_background(self):
        page = self.folder / "run/yorha-2b/coding jobs.html"
        page.write_text("<title>2B</title>")
        self.outside(self.browser_pane(2, page.as_uri() + "?see-through"))
        self.assertEqual(self.received_by("xdg-open"), [page.as_uri()])

    def test_only_web_pages_and_local_visuals_open(self):
        secret = self.folder / KEY
        secret.write_text("private")
        for address in ("about:blank", "chrome://settings/" + KEY, "javascript:alert(1)", "--incognito", "",
                        f"data:text/html,{KEY}", f"https://a:{KEY}@example.org/", f"http://[{KEY}", secret.as_uri(),
                        f"file:///missing/{KEY}.html", (self.folder / f"{KEY}.html").as_uri(), f"http://localhost/\n{KEY}"):
            with self.subTest(address):
                said = self.refused(self.browser_pane(2, address), window=True)
                self.assertIn("can't be opened outside", said)
                self.assertNotIn(KEY, said)


if __name__ == "__main__":
    unittest.main()
