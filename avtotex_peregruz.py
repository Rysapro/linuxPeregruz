import sys
import os
import cv2
import queue
import threading
import time
import logging
from ultralytics import solutions
from datetime import datetime
import http.client
import json
import monProd as monitoring

# Подавление предупреждений
os.environ['YOLO_VERBOSE'] = 'False'
logging.getLogger('ultralytics').setLevel(logging.ERROR)
cv2.setLogLevel(0)

class VideoCapture:
    def __init__(self, name):
        self.cap = cv2.VideoCapture(name)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        self.q = queue.Queue()
        t = threading.Thread(target=self._reader)
        t.daemon = True
        t.start()

    def _reader(self):
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            if not self.q.empty():
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    pass
            self.q.put(frame)
        self.cap.release()

    def read(self):
        try:
            return True, self.q.get(timeout=5)
        except queue.Empty:
            return False, None

    def isOpened(self):
        return self.cap.isOpened()

    def release(self):
        self.cap.release()

    def get(self, propId):
        return self.cap.get(propId)

# --- Конфигурация для Linux ---
RTSP_URL = "rtsp://admin:user12345@192.168.162.12:554/Streaming/Channels/101"
ORIGINAL_REGION_POINTS = [(2492, 0), (1960, 1520)]
# Путь к модели (убедитесь, что файл лежит рядом со скриптом)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "best_9.pt") 
monTokenOut = '0408405f-3f92-40ae-8642-9ec92f4cadf4'

def suppress_all_output():
    sys.stdout = open(os.devnull, 'w')
    sys.stderr = open(os.devnull, 'w')

def restore_output():
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__

# ----- Инициализация -----
try:
    print("Запуск нейросети...")
    suppress_all_output()
    counter = solutions.ObjectCounter(
        show=False,
        region=ORIGINAL_REGION_POINTS,
        model=MODEL_PATH,
        tracker="botsort.yaml",
    )
    restore_output()
    print("Модель успешно загружена.")
except Exception as e:
    restore_output()
    print(f"Ошибка инициализации: {e}")
    sys.exit(1)

# Главный цикл
while True:
    cap_stream = None
    try:
        print(f"Подключение к RTSP...")
        cap_stream = VideoCapture(RTSP_URL)

        if not cap_stream.isOpened():
            raise IOError("Поток недоступен.")

        previous_in_count = 0

        while cap_stream.isOpened():
            success, im0 = cap_stream.read()
            if not success or im0 is None:
                print("Потеря кадров, переподключение...")
                break

            suppress_all_output()
            try:
                results = counter(im0)
            finally:
                restore_output()

            current_in_count = counter.in_count

            if current_in_count > previous_in_count:
                now = datetime.now()
                print(f"[{now.strftime('%H:%M:%S')}] Объект вошел. ID: {current_in_count}")
                # Отправка в мониторинг
                monitoring.sendMonitoring("out", monTokenOut)

            previous_in_count = current_in_count

            # В Linux на сервере cv2.waitKey не нужен для работы, 
            # но мы оставим небольшую паузу для разгрузки процессора
            time.sleep(0.001)

    except Exception as e:
        print(f"Ошибка: {e}. Рестарт через 5 сек...")
        time.sleep(5)
    finally:
        if cap_stream:
            cap_stream.release()