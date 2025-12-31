import http.client
import mimetypes
from codecs import encode
import datetime
import os
import time # Добавлен импорт time для time.sleep()

def sendMonitoring(type, token, screenshot_filename=None):
    """
    Отправляет данные мониторинга и, опционально, скриншот на API.
    Использует формат multipart/form-data.
    """
    #url = "192.168.6.36"
    #port = 443
    url = "monitoring.gpti.kg"
    path = f"/api/v1/camera/fixed/{token}"
    
    # Проверка, нужно ли отправлять файл и существует ли он
    send_image = screenshot_filename and os.path.exists(screenshot_filename)
    if screenshot_filename and not send_image:
        print(f"[API] Error: Image file not found at {screenshot_filename}")
        # Можно завершить выполнение, если файл указан, но не найден
        # return False 

    for attempt in range(4):
        try:
            conn = http.client.HTTPConnection(url, timeout=10)
            
            boundary = '---PythonFormDataBoundary---'
            headers = {
                'Content-Type': f'multipart/form-data; boundary={boundary}',
                'Accept': 'application/json'
            }

            # Подготовка тела multipart
            dataList = []
            
            # 1. Поле 'type'
            dataList.append(encode('--' + boundary))
            dataList.append(encode('Content-Disposition: form-data; name="type"'))
            dataList.append(encode(''))
            dataList.append(encode(str(type)))
            
            # 2. Поле 'fix_date'
            dataList.append(encode('--' + boundary))
            dataList.append(encode('Content-Disposition: form-data; name="fix_date"'))
            dataList.append(encode(''))
            dataList.append(encode(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            
            # 3. Поле файла 'images[]' (если он есть)
            if send_image:
                dataList.append(encode('--' + boundary))
                dataList.append(encode(f'Content-Disposition: form-data; name="images[]"; filename="{os.path.basename(screenshot_filename)}"'))
                file_type = mimetypes.guess_type(screenshot_filename)[0] or 'application/octet-stream'
                dataList.append(encode(f'Content-Type: {file_type}'))
                dataList.append(encode(''))
                
                with open(screenshot_filename, "rb") as image_file:
                    dataList.append(image_file.read())
            
            dataList.append(encode('--' + boundary + '--'))
            dataList.append(encode(''))
            
            body = b'\r\n'.join(dataList)
            
            conn.request("POST", path, body, headers)
            res = conn.getresponse()
            status = res.status
            data = res.read().decode()

            print(f"[API] Попытка {attempt + 1}: статус {status}, ответ: {data}")

            if status == 201:
                return True
            
        except http.client.HTTPException as e:
            print(f"[API] HTTP Error on attempt {attempt + 1}: {e}")
        except ConnectionRefusedError:
            print(f"[API] Connection refused on attempt {attempt + 1}. Is the server running?")
        except Exception as e:
            print(f"[API] An unexpected error occurred on attempt {attempt + 1}: {e}")
        finally:
            if 'conn' in locals() and conn:
                conn.close()

        time.sleep(1) # Пауза перед повторной попыткой

    return False