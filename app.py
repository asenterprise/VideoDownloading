"""GUI for downloading video streams from supported sites."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from downloader import QUALITY_PRESETS, download, list_formats
from paths import default_download_dir


class VideoDownloaderApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Video Downloader")
        self.minsize(560, 440)
        self.geometry("680x500")

        self._msg_queue: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(default_download_dir()))
        self.quality_var = tk.StringVar(value="720p")
        self.status_var = tk.StringVar(
            value="Paste a video link and click Download"
        )
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self.after(100, self._poll_queue)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        root = ttk.Frame(self, padding=10)
        root.pack(fill=tk.BOTH, expand=True)

        ttk.Label(root, text="Video URL:").grid(row=0, column=0, sticky="w")

        url_row = ttk.Frame(root)
        url_row.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
        url_row.columnconfigure(0, weight=1)

        self.url_entry = tk.Entry(
            url_row,
            textvariable=self.url_var,
            font=("Segoe UI", 10),
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self._bind_paste_shortcuts()

        ttk.Button(url_row, text="Paste", command=self._paste_url, width=8).grid(
            row=0, column=1, padx=(0, 4)
        )
        ttk.Button(url_row, text="Clear", command=self._clear_url, width=8).grid(
            row=0, column=2
        )

        ttk.Label(
            root,
            text="Ctrl+V to paste a video URL (YouTube, cloud drives, etc.)",
            foreground="gray",
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=10)

        ttk.Label(root, text="Save to folder:").grid(row=3, column=0, sticky="w")
        out_entry = ttk.Entry(root, textvariable=self.output_var)
        out_entry.grid(row=4, column=0, sticky="ew", **pad)
        ttk.Button(root, text="Browse…", command=self._pick_folder).grid(
            row=4, column=1, sticky="e", **pad
        )

        ttk.Label(root, text="Quality:").grid(row=5, column=0, sticky="w")
        quality_cb = ttk.Combobox(
            root,
            textvariable=self.quality_var,
            values=list(QUALITY_PRESETS.keys()),
            state="readonly",
            width=24,
        )
        quality_cb.grid(row=6, column=0, sticky="w", **pad)

        btn_row = ttk.Frame(root)
        btn_row.grid(row=7, column=0, columnspan=2, sticky="ew", **pad)
        self.download_btn = ttk.Button(
            btn_row, text="Download", command=self._start_download
        )
        self.download_btn.pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(btn_row, text="Formats", command=self._show_formats).pack(
            side=tk.LEFT
        )
        ttk.Button(btn_row, text="Open folder", command=self._open_folder).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        self.progress = ttk.Progressbar(
            root, variable=self.progress_var, maximum=100, mode="determinate"
        )
        self.progress.grid(row=8, column=0, columnspan=2, sticky="ew", **pad)

        ttk.Label(root, textvariable=self.status_var).grid(
            row=9, column=0, columnspan=2, sticky="w", **pad
        )

        log_frame = ttk.LabelFrame(root, text="Log")
        log_frame.grid(row=10, column=0, columnspan=2, sticky="nsew", **pad)
        root.rowconfigure(10, weight=1)
        root.columnconfigure(0, weight=1)

        self.log = tk.Text(log_frame, height=12, wrap=tk.WORD, state=tk.DISABLED)
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.url_entry.focus_set()

    def _bind_paste_shortcuts(self) -> None:
        """Ctrl+V / Shift+Insert paste into the URL field (ttk.Entry is unreliable on Windows)."""
        sequences = (
            "<Control-v>",
            "<Control-V>",
            "<Control-Key-v>",
            "<Control-Key-V>",
            "<Shift-Insert>",
        )

        def on_paste(event: tk.Event | None = None) -> str:
            if event is not None and event.widget is not self.url_entry:
                return ""
            self._paste_url(show_warnings=False)
            return "break"

        for seq in sequences:
            self.url_entry.bind(seq, on_paste, add="+")

        # Fallback when the entry is focused but the themed widget ate the key event.
        self.bind_all("<Control-Key-v>", self._on_global_paste, add="+")
        self.bind_all("<Control-Key-V>", self._on_global_paste, add="+")

    def _on_global_paste(self, event: tk.Event) -> str:
        if self.focus_get() is not self.url_entry:
            return ""
        self._paste_url(show_warnings=False)
        return "break"

    def _paste_url(self, show_warnings: bool = True) -> None:
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:
            if show_warnings:
                messagebox.showwarning("Paste", "Clipboard is empty or unavailable")
            return
        if not text:
            if show_warnings:
                messagebox.showwarning("Paste", "Clipboard is empty")
            return

        entry = self.url_entry
        try:
            if entry.selection_present():
                entry.delete("sel.first", "sel.last")
                entry.insert("insert", text)
            else:
                entry.delete(0, tk.END)
                entry.insert(0, text)
        except tk.TclError:
            self.url_var.set(text)

        entry.icursor(tk.END)
        entry.focus_set()
        self.status_var.set("Link pasted — click Download")

    def _clear_url(self) -> None:
        self.url_var.set("")
        self.url_entry.focus_set()

    def _log(self, text: str) -> None:
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def _pick_folder(self) -> None:
        path = filedialog.askdirectory(initialdir=self.output_var.get())
        if path:
            self.output_var.set(path)

    def _open_folder(self) -> None:
        path = Path(self.output_var.get())
        path.mkdir(parents=True, exist_ok=True)
        import os

        os.startfile(path)

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.download_btn.configure(state=state)

    def _show_formats(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("URL", "Enter a video URL")
            return

        def worker() -> None:
            try:
                lines = list_formats(url)
                text = "\n".join(lines) if lines else "No formats found"
                self._msg_queue.put(("formats", text))
            except Exception as exc:
                self._msg_queue.put(("error", str(exc)))

        self._log("Fetching available formats…")
        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, status: dict) -> None:
        self._msg_queue.put(("progress", status))

    def _start_download(self) -> None:
        if self._worker and self._worker.is_alive():
            return

        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("URL", "Enter a video URL")
            return

        output = Path(self.output_var.get().strip() or ".")
        quality = self.quality_var.get()

        self.progress_var.set(0)
        self._set_busy(True)
        self._log(f"Started: {url}")
        self.status_var.set("Connecting to stream…")

        def worker() -> None:
            try:
                result = download(
                    url,
                    output,
                    quality_label=quality,
                    on_progress=self._on_progress,
                )
                self._msg_queue.put(
                    (
                        "done",
                        f"Saved to: {result.filepath}\nTitle: {result.title}",
                    )
                )
            except Exception as exc:
                self._msg_queue.put(("error", str(exc)))

        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self._msg_queue.get_nowait()
                if kind == "progress":
                    self._handle_progress(payload)
                elif kind == "done":
                    self._handle_done(payload)
                elif kind == "error":
                    self._handle_error(payload)
                elif kind == "formats":
                    self._log(payload)
                    self.status_var.set("Format list is in the log")
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _handle_progress(self, status: dict) -> None:
        if status.get("status") == "downloading":
            total = status.get("total_bytes") or status.get("total_bytes_estimate")
            downloaded = status.get("downloaded_bytes", 0)
            speed = status.get("speed")
            eta = status.get("eta")
            if total:
                pct = downloaded / total * 100
                self.progress_var.set(pct)
            parts = []
            if speed:
                parts.append(f"{speed / 1024 / 1024:.1f} MB/s")
            if eta is not None:
                parts.append(f"~{eta}s left")
            extra = ", ".join(parts)
            self.status_var.set(
                f"Downloading… {self.progress_var.get():.0f}%"
                + (f" ({extra})" if extra else "")
            )
        elif status.get("status") == "finished":
            self.progress_var.set(100)
            self.status_var.set("Merging video and audio…")

    def _handle_done(self, message: str) -> None:
        self._set_busy(False)
        self.progress_var.set(100)
        self.status_var.set("Download complete")
        self._log(message)
        messagebox.showinfo("Done", message)

    def _handle_error(self, message: str) -> None:
        self._set_busy(False)
        self.status_var.set("Error")
        self._log(f"Error: {message}")
        messagebox.showerror("Error", message)


def main() -> None:
    app = VideoDownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
