"""
Main application for Virtual Library (uses ui_virtual_library.py and virtual_library_backend.py)
Run: python virtual_library_main.py
"""
import sys
import os
import threading
from functools import partial
from PyQt5 import QtCore, QtGui, QtWidgets

from ui_virtual_library import Ui_MainWindow
import virtual_library_backend as backend


class DownloadThread(QtCore.QThread):
    progress = QtCore.pyqtSignal(str)
    finished = QtCore.pyqtSignal(bool, str)

    def __init__(self, url, out_path):
        super().__init__()
        self.url = url
        self.out_path = out_path

    def run(self):
        def cb(s): self.progress.emit(s)
        ok, msg = backend.download_file(self.url, self.out_path, progress_callback=cb)
        self.finished.emit(ok, msg)
        
    def closeEvent(self, event):
        # Make sure the QThread(s) are stopped before exiting
        try:
            if hasattr(self, "download_thread") and self.download_thread.isRunning():
                self.download_thread.quit()
                self.download_thread.wait()
        except Exception as exc:
            print(f"Thread shutdown error: {exc}")
        event.accept()


class ResultCard(QtWidgets.QWidget):
    def __init__(self, info, parent=None):
        super().__init__(parent)
        self.info = info
        self._setup_ui()

    def _setup_ui(self):
        h = QtWidgets.QHBoxLayout(self)
        self.cover_label = QtWidgets.QLabel()
        self.cover_label.setFixedSize(80, 120)
        self.cover_label.setScaledContents(True)
        h.addWidget(self.cover_label)
        v = QtWidgets.QVBoxLayout()
        title = QtWidgets.QLabel(f"<b>{self.info.get('title')}</b>")
        title.setWordWrap(True)
        v.addWidget(title)
        author = QtWidgets.QLabel(self.info.get("author", ""))
        author.setWordWrap(True)
        v.addWidget(author)
        self.btn = QtWidgets.QPushButton("Download")
        v.addWidget(self.btn)
        h.addLayout(v)
        # load cover async
        cover = self.info.get("cover_url")
        if cover:
            threading.Thread(target=self._load_cover, args=(cover,), daemon=True).start()
        else:
            self.cover_label.setText("No cover")

    def _load_cover(self, url):
        try:
            r = __import__("requests").get(url, timeout=10)
            if r.status_code == 200:
                pix = QtGui.QPixmap()
                pix.loadFromData(r.content)
                self.cover_label.setPixmap(pix)
        except Exception:
            pass
        
    def closeEvent(self, event):
        # Make sure the QThread(s) are stopped before exiting
        try:
            if hasattr(self, "download_thread") and self.download_thread.isRunning():
                self.download_thread.quit()
                self.download_thread.wait()
        except Exception as exc:
            print(f"Thread shutdown error: {exc}")
        event.accept()


class VirtualLibraryApp(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.active_threads = []
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.setWindowTitle("Virtual Library")
        self.resize(760, 600)

        self.ui.searchButton.clicked.connect(self.start_search)
        self.ui.bookInput.returnPressed.connect(self.start_search)

    def set_status(self, text):
        self.ui.statusLabel.setText(text)

    def clear_results(self):
        layout = self.ui.scrollAreaLayout
        for i in reversed(range(layout.count())):
            w = layout.itemAt(i).widget()
            if w:
                w.setParent(None)

    def start_search(self):
        q = self.ui.bookInput.text().strip()
        if not q:
            self.set_status("Please enter a query.")
            return
        self.set_status("Searching OpenLibrary...")
        self.clear_results()
        threading.Thread(target=self._search_thread, args=(q,), daemon=True).start()

    def _search_thread(self, query):
        results = backend.search_openlibrary(query, limit=10)
        if not results:
            self._append_status("No OpenLibrary results. Trying Internet Archive...")
            ia = backend.search_internet_archive(query, rows=8)
            for item in ia:
                results.append({
                    "title": item.get("title"),
                    "author": ", ".join(item.get("creator") or []) if item.get("creator") else "",
                    "cover_url": None,
                    "olid": None,
                    "ia_identifier": item.get("identifier")
                })
        # Also find google pdf links (so user may click Download on a result and we can try google)
        # update UI
        QtCore.QMetaObject.invokeMethod(self, "_display_results", QtCore.Qt.QueuedConnection, QtCore.Q_ARG(list, results))

    @QtCore.pyqtSlot(list)
    def _display_results(self, results):
        if not results:
            self.set_status("No results found.")
            return
        self.set_status(f"Found {len(results)} results.")
        layout = self.ui.scrollAreaLayout
        for info in results:
            card = ResultCard(info)
            card.btn.clicked.connect(partial(self.download_for_result, info))
            layout.insertWidget(layout.count() - 1, card)

    def _append_status(self, text):
        QtCore.QMetaObject.invokeMethod(self, "set_status", QtCore.Qt.QueuedConnection, QtCore.Q_ARG(str, text))

    def download_for_result(self, info):
        title = info.get("title") or "book"
        safe = "".join(c for c in title if c.isalnum() or c in (" ", "-", "_")).rstrip().replace(" ", "_")
        # attempt Internet Archive (preferred)
        identifier = info.get("ia_identifier")
        if not identifier and info.get("title"):
            ia = backend.search_internet_archive(info.get("title"), rows=4)
            identifier = ia[0]["identifier"] if ia else None
        if identifier:
            self.set_status("Found Internet Archive item; fetching files...")
            files = backend.get_ia_download_links(identifier)
            preferred = None
            for ext in ("PDF", "EPUB", "Text", "DjVu"):
                for f in files:
                    if f.get("format") and ext.lower() in (f.get("format") or "").lower():
                        preferred = f
                        break
                if preferred:
                    break
            if not preferred and files:
                preferred = files[0]
            if preferred:
                url = preferred["url"]
                out_name = f"{safe}_{identifier}_{preferred.get('name') or 'file'}"
                out_path = os.path.join(backend.BOOKS_FOLDER, out_name)
                if not os.path.splitext(out_path)[1]:
                    out_path += ".pdf"
                self._do_download(url, out_path, {"title": title, "source": "Internet Archive", "identifier": identifier})
                return
        # Try OpenLibrary edition for 'ocaid'
        olid = info.get("olid")
        if olid:
            try:
                r = __import__("requests").get(f"https://openlibrary.org/books/{olid}.json", timeout=8)
                if r.status_code == 200:
                    ed = r.json()
                    ocaid = ed.get("ocaid")
                    if ocaid:
                        files = backend.get_ia_download_links(ocaid)
                        if files:
                            pref = next((f for f in files if f.get("format") and "pdf" in (f.get("format") or "").lower()), files[0])
                            url = pref["url"]
                            out_name = f"{safe}_{ocaid}_{pref.get('name') or 'file'}"
                            out_path = os.path.join(backend.BOOKS_FOLDER, out_name)
                            if not os.path.splitext(out_path)[1]:
                                out_path += ".pdf"
                            self._do_download(url, out_path, {"title": title, "source": "Internet Archive(via OL)", "identifier": ocaid})
                            return
            except Exception:
                pass
        # No IA found - try Google PDFs (API preferred)
        self.set_status("Trying Google search for PDFs (API preferred).")
        threading.Thread(target=self._google_and_download, args=(info, safe), daemon=True).start()

    def _google_and_download(self, info, safe_title):
        query = info.get("title") or ""
        pdf_urls = backend.google_search_pdfs(query, max_results=8)
        if not pdf_urls:
            self._append_status("No Google PDF links found for this item.")
            return
        # try each url until one downloads
        for i, url in enumerate(pdf_urls):
            self._append_status(f"Attempting download from Google result {i+1}...")
            # if it's a drive share, convert
            converted = backend.drive_view_to_direct(url) or url
            out_path = os.path.join(backend.BOOKS_FOLDER, f"{safe_title}_google_{i}")
            if not os.path.splitext(out_path)[1]:
                out_path += ".pdf"
            ok, msg = backend.download_file(converted, out_path)
            if ok:
                # save record
                rec = {"title": info.get("title"), "path": msg, "source": "Google Search"}
                backend.save_book_record(rec)
                self._append_status(f"Downloaded via Google: {msg}")
                return
            else:
                self._append_status(f"Failed: {msg}")
        self._append_status("All Google attempts failed. Try different result or query.")

    def _do_download(self, url, out_path, meta):
        self.set_status(f"Starting download from {meta.get('source')}...")
        worker = DownloadThread(url, out_path)
        worker.progress.connect(self.set_status)
        
        def on_finished(ok, msg):
            if ok:
                self.set_status(f"Downloaded: {msg}")
                rec = {"title": meta.get("title"), "path": msg, "source": meta.get("source")}
                if meta.get("identifier"): rec["id"] = meta.get("identifier")
                backend.save_book_record(rec)
            else:
                self.set_status(f"Download failed: {msg}")
        worker.finished.connect(on_finished)
        self.active_threads.append(worker)   # <--- Track the thread!
        worker.finished.connect(lambda *_: self.active_threads.remove(worker))  # Remove thread when finished
        worker.start()
        
    def closeEvent(self, event):
        # Make sure the QThread(s) are stopped before exiting
        try:
            if hasattr(self, "download_thread") and self.download_thread.isRunning():
                self.download_thread.quit()
                self.download_thread.wait()
        except Exception as exc:
            print(f"Thread shutdown error: {exc}")
        # Ensure all active threads are safely stopped
        for thread in getattr(self, "active_threads", []):
            if thread.isRunning():
                thread.quit()
                thread.wait()
        event.accept()
        


def main():
    app = QtWidgets.QApplication(sys.argv)
    win = VirtualLibraryApp()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
