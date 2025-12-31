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

# Подавление предупреждений от ultralytics и OpenCV
os.environ['YOLO_VERBOSE'] = 'False'
logging.getLogger('ultralytics').setLevel(logging.ERROR)
cv2.setLogLevel(0)

# Класс для захвата видео без буфера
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
            # Таймаут нужен, чтобы скрипт не завис, если камера отключится
            return True, self.q.get(timeout=10)
        except queue.Empty:
            return False, None

    def isOpened(self):
        return self.cap.isOpened()

    def release(self):
        self.cap.release()
        with self.q.mutex:
            self.q.queue.clear()

    def get(self, propId):
        return self.cap.get(propId)

# ----- Конфигурация для Linux -----
RTSP_URL = "rtsp://admin:user12345@10.10.22.130:554/Streaming/Channels/101"
ORIGINAL_REGION_POINTS = [(1350, 250), (1350, 650)]

# Автоматическое определение пути к модели в папке со скриптом
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "best_30.pt") # Переименуйте файл модели в best_30.pt

monTokenIn = '47ac78b2-ceba-4e5f-80d4-251526c7d282'

def suppress_all_output():
    sys.stdout = open(os.devnull, 'w')
    sys.stderr = open(os.devnull, 'w')

def restore_output():
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__

# ----- Инициализация системы -----
try:
    print("Запуск нейросети и инициализация счетчика...")
    suppress_all_output()
    counter = solutions.ObjectCounter(
        show=False,
        region=ORIGINAL_REGION_POINTS,
        model=MODEL_PATH,
        tracker="botsort.yaml",
    )
    restore_output()
    print("Система готова к работе.")
except Exception as e:
    restore_output()
    print(f"Ошибка при инициализации: {e}")
    sys.exit(1)

# Главный цикл обработки
while True:
    cap_stream = None
    try:
        print(f"Подключение к RTSP: {RTSP_URL}")
        cap_stream = VideoCapture(RTSP_URL)

        if not cap_stream.isOpened():
            raise IOError("Не удалось открыть RTSP поток.")

        previous_out_count = 0

        while cap_stream.isOpened():
            success, im0 = cap_stream.read()
            if not success or im0 is None:
                print("Проблема с получением кадров. Переподключение...")
                break

            # Обработка кадра
            suppress_all_output()
            try:
                results = counter(im0)
            finally:
                restore_output()

            current_out_count = counter.out_count

            # Проверяем событие OUT (выход) и отправляем как IN
            if current_out_count > previous_out_count:
                now = datetime.now()
                time_str = now.strftime("%H:%M:%S")
                print(f"[{time_str}] Объект ВЫШЕЛ (отправлено как IN). Всего: {current_out_count}")
                
                # Отправка данных в мониторинг
                monitoring.sendMonitoring("in", monTokenIn)

            previous_out_count = current_out_count
            
            # Небольшая пауза для предотвращения перегрузки CPU
            time.sleep(0.001)

    except Exception as e:
        print(f"Ошибка в основном цикле: {e}")
        print("Повторная попытка через 5 секунд...")
        if cap_stream:
            cap_stream.release()
        time.sleep(5)
    finally:
        if cap_stream:
            cap_stream.release()