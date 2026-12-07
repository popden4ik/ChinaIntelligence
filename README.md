# China Intelligence Platform

Минимальный прототип для Windows: приложение создаёт одну явно синтетическую запись, сохраняет её в JSON и читает обратно. Внешние сайты, базы данных и API не используются. Синтетическая запись не является сведением о реальном товаре; `source_url` оставлен пустым.

## Требования

- Windows 10/11
- Python 3.10 или новее

Используются только модули стандартной библиотеки Python. Установка зависимостей не требуется; `requirements.txt` оставлен для последующего развития проекта.

## Запуск в PowerShell

Из корневой папки репозитория:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m app.main
```

При необходимости разрешить локальную активацию окружения только для текущего процесса:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Приложение создаёт `data/demo_record.json`, печатает сохранённую запись и дату `created_at` в UTC. Запуск повторно перезаписывает этот демонстрационный файл.

## Тесты

```powershell
python -m unittest discover -s tests -v
```

Тест проверяет чтение и запись JSON, корректность даты создания и сохранение китайского текста в UTF-8.
