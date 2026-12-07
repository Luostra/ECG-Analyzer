# ECG Analyzer

ECG Analyzer — настольное приложение для визуализации и анализа записей электрокардиограммы. Оно позволяет фильтровать сигнал, находить R-пики, рассчитывать показатели сердечного ритма и выделять участки с отдельными признаками его нарушений.

Приложение работает локально с записями в формате WFDB. Для разработки и тестирования использовался набор данных MIT-BIH Arrhythmia Database. Также можно открывать совместимые записи из других наборов данных.

![Главное окно ECG Analyzer](docs/images/screenshot.png)

## Запуск готовой сборки

Архивы готовых сборок размещаются в разделе [Releases](https://github.com/Luostra/ECG-Analyzer/releases). Для запуска готовой сборки устанавливать Python не требуется.

### Windows 10 и 11

Скачайте архив zip, полностью распакуйте его и запустите `ECG-Analyzer.exe`. Папка `_internal` должна находиться рядом с исполняемым файлом.

### Linux

Cкачайте и распакуйте архив tar.gz. Откройте терминал в распакованной папке, где находится исполняемый файл `ECG-Analyzer`. При необходимости предоставьте файлу право на выполнение и откройте приложение.

```bash
chmod +x ./ECG-Analyzer
./ECG-Analyzer
```

На Ubuntu и Lubuntu для работы приложения требуется дополнительная библиотека libxcb-cursor0. Если при запуске возникает ошибка загрузки плагина Qt xcb, установите системный пакет и повторите запуск.

```bash
sudo apt update
sudo apt install libxcb-cursor0
```

## Быстрый пример анализа

1. Скачайте файлы `100.hea`, `100.dat` и `100.atr` из [MIT-BIH Arrhythmia Database](https://physionet.org/content/mitdb/1.0.0/) и сохраните их в одной папке.
2. Нажмите **Открыть файл записи…** и выберите `100.hea`. Если в папке несколько записей, воспользуйтесь кнопкой **Выбрать папку с записями**.
3. Выберите канал, нажмите **Применить фильтр**, затем **Обнаружить R-пики**. Найденные пики появятся на графике, а рассчитанные показатели — в панелях анализа.
4. Нажмите **Оценить точность обнаружения**, чтобы сравнить найденные пики с разметкой из `100.atr`.
5. Чтобы сохранить результаты в CSV, нажмите **Экспорт результатов**.

## Запуск из исходного кода

Рекомендуемая версия Python 3.12. Клонируйте репозиторий и перейдите в каталог проекта.

```bash
git clone https://github.com/Luostra/ECG-Analyzer.git
cd ECG-Analyzer
```

### С Conda

Выполните команды в Anaconda Prompt на Windows или в терминале с настроенной Conda на Linux.

```bash
conda create -n ecg-analyzer python=3.12 pip
conda activate ecg-analyzer
python -m pip install -r requirements.txt
python main.py
```

### Без Conda

Создайте виртуальное окружение `.venv` и запускайте Python из него. Для повторного запуска достаточно последней команды из соответствующего блока.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**Linux**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```
