"""PyInstaller'ın başlangıç betiği (paket göreli içe aktarma kullandığı için
xyplotter/app.py doğrudan verilemiyor)."""
import multiprocessing
import sys

from xyplotter.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()     # vpype 'multiprocess' kullanabiliyor
    sys.exit(main())
