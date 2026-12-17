# TaskFlow Android с Sico-GUI и Appium

Sico-GUI получает задачу, историю действий и текущий PNG. Раннер проверяет `tool_call`, границы экрана и пакет приложения, затем передаёт действие в Appium. Pytest сверяет итог с интерфейсом и API. В отчёте видны и заявление модели о завершении, и результат независимой проверки.

## Подготовка Windows

В корне репозитория установите мобильные зависимости в проектное окружение. Для Android пригодятся Android SDK, JDK 17, профиль `TaskFlow_API35`, существующий Appium и драйвер UiAutomator2. [Подготовка Android и Appium](TaskFlow_Appium_Quickstart.md)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ai-mobile.txt
```

В отдельном PowerShell запустите эмулятор с новым файлом данных. Используйте выделенный профиль для тестов. Команда ниже оставляет окно эмулятора доступным для наблюдения. Для фонового запуска можно добавить `-no-window`.

```powershell
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$emulator = Join-Path $env:ANDROID_HOME 'emulator\emulator.exe'
& $emulator -list-avds
$testDevice = Join-Path $env:TEMP ('taskflow-mobile-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testDevice | Out-Null
& $emulator -avd TaskFlow_API35 -port 5556 -data (Join-Path $testDevice 'userdata-qemu.img') -no-snapshot
```

Соберите debug APK командой `gradlew.bat assembleDebug` из `D:\automation-practice\app\mobile-android`, если готового APK ещё нет. В рабочем PowerShell установите его после загрузки Android.

```powershell
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
$apk = 'D:\automation-practice\app\mobile-android\app\build\outputs\apk\debug\app-debug.apk'
& $adb devices -l
& $adb -s emulator-5556 shell getprop sys.boot_completed
& $adb -s emulator-5556 install -r $apk
& $adb -s emulator-5556 shell cmd package resolve-activity --brief com.taskflow.app
```

В ещё одном PowerShell запустите Appium. Если `/status` уже отвечает, используйте существующий сервер и завершите активную сессию Inspector перед прогоном.

```powershell
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$env:JAVA_HOME = 'C:\Program Files\Microsoft\jdk-17.0.20.8-hotspot'
appium.cmd driver list --installed
appium.cmd --address 127.0.0.1 --port 4723 --log-level warn
```

## Изолированный TaskFlow

Тесты регистрируют отдельный тестовый аккаунт на сценарий. Команды поднимают новую БД и backend на `18080`. Приложение Android подключается к этому порту через `10.0.2.2`, а Python-клиент через `localhost`. Ввод логина и пароля выполняет фикстура до первого запроса к модели. По завершении фикстуры удаляют задачи и выходят из аккаунта на устройстве. Тестовые аккаунты остаются в БД до удаления тома этого Compose-проекта.

```powershell
$appCompose = 'D:\automation-practice\app\compose.yaml'
$project = 'taskflow-mobile-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$overlay = Join-Path $env:TEMP "$project.yaml"
@'
services:
  backend:
    ports: !override
      - '127.0.0.1:18080:8000'
'@ | Set-Content -LiteralPath $overlay -Encoding ascii
$env:POSTGRES_DB = 'taskflow_mobile'
$env:POSTGRES_USER = 'taskflow_mobile'
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:APP_ENV = 'test'
$env:AI_ENABLED = 'false'
$env:AI_LAB_ENABLED = 'false'
$env:ALLOWED_ORIGINS = 'http://localhost:5173,http://localhost:18080'
docker compose -p $project -f $appCompose -f $overlay up -d --wait --wait-timeout 90 backend
Invoke-RestMethod http://localhost:18080/health
```

После окончания работы удалить этот тестовый стенд вместе с его БД можно командой `docker compose -p $project -f $appCompose -f $overlay down --volumes` в том же окне PowerShell.

## Модель

В Unsloth Studio загрузите уже скачанную `Xylolabs/Sico-GUI-4B-GGUF` в Q8_0 с vision. Раннер использует адрес `http://127.0.0.1:10088/v1` по умолчанию. Статус `loaded: true` подтверждает загрузку, а успешный S01 проверяет, что на реальном скриншоте модель находит кнопку и открывает форму. При `No model loaded` проверьте, какая модель загружена в Studio.

```powershell
Invoke-RestMethod http://127.0.0.1:4723/status
(Invoke-RestMethod http://127.0.0.1:10088/v1/models).data |
    Where-Object id -eq 'Xylolabs/Sico-GUI-4B-GGUF' |
    Select-Object id, loaded, quant
```

Вариант с отдельным `llama-server` использует ту же локальную копию весов и проектора. Выберите сохранённый snapshot и GPU с достаточной свободной VRAM. При запуске второй модели одновременно со Studio GPU-память нужна обоим процессам. [Файлы модели и проектора](https://huggingface.co/Xylolabs/Sico-GUI-4B-GGUF/tree/3f36dac1a7fda1a2c753aeea1c621ac1b18b423c)

```powershell
$snapshot = Join-Path $env:USERPROFILE '.cache\huggingface\hub\models--Xylolabs--Sico-GUI-4B-GGUF\snapshots\3f36dac1a7fda1a2c753aeea1c621ac1b18b423c'
$server = Join-Path $env:USERPROFILE '.unsloth\llama.cpp\build\bin\Release\llama-server.exe'
& $server --list-devices
& $server -m (Join-Path $snapshot 'Sico-GUI-4B-Q8_0.gguf') `
    --mmproj (Join-Path $snapshot 'mmproj-Q8_0.gguf') `
    --alias Xylolabs/Sico-GUI-4B-GGUF --jinja -ngl 99 -c 8192 --host 127.0.0.1 --port 8080
```

## Запуск тестов

Из корня тестового проекта укажите адрес изолированного API. Если `.env` ещё отсутствует, создайте его из `.env.example`. На порту модели `8080` задайте `AI_MOBILE_LLM__BASE_URL=http://127.0.0.1:8080/v1`. Для защищённого локального API можно задать `SICO_API_KEY`, с запасным вариантом `OPENAI_API_KEY`.

```powershell
$env:AI_MOBILE_RUN = '1'
$env:AI_MOBILE_APPIUM__DEVICE_UDID = 'emulator-5556'
Set-Item -Path 'Env:HTTP_CLIENT.BASE_URL' -Value 'http://localhost:18080'

# S01, затем S02
.\.venv\Scripts\python.exe -m pytest -m ai_mobile -k ai_open_create_form -v `
    --alluredir artifacts/ai_mobile/allure-s01
.\.venv\Scripts\python.exe -m pytest -m ai_mobile -k ai_create_task -v `
    --alluredir artifacts/ai_mobile/allure-s02

# Все десять сценариев
.\.venv\Scripts\python.exe -m pytest tests/ai_mobile -m ai_mobile -v `
    --alluredir artifacts/ai_mobile/allure-full

# Проверки Python без запроса к LLM или Android
.\.venv\Scripts\python.exe -m pytest tests/unit/ai_agent tests/integration -q
```

Для запуска на другом порту стенда согласуйте `HTTP_CLIENT.BASE_URL`, `AI_MOBILE_TARGET__HOST_API_URL`, `AI_MOBILE_TARGET__DEVICE_API_URL` и разрешённые origins backend. Чтобы настроить лимиты, скопируйте [пример TOML](../configs/ai_mobile.example.toml) в `configs/ai_mobile.local.toml` и задайте `$env:AI_MOBILE_CONFIG = 'configs/ai_mobile.local.toml'`. Переменные процесса имеют приоритет над TOML, а TOML над значениями `.env`.

Для сравнения моделей задайте `AI_MOBILE_LLM__MODEL_ID` согласно `/v1/models`. При `auto` в списке должна быть ровно одна модель. Для сравнения квантований загружайте нужный вариант в Studio между прогонами и сохраняйте один и тот же APK, сценарии, лимиты и масштаб координат. В manifest записывается квантование, если сервер сообщает его в `/v1/models`.

## Добавление сценария

Добавьте тест в `tests/ai_mobile` с новым уникальным ID в `pytest.mark.ai_mobile`. Фикстура `logged_in_driver` открывает Dashboard. Для подготовки данных возьмите `task_state`. Передайте `ai_case` задачу на русском или английском и функцию проверки итогового состояния. В этой функции можно сверить снимки списка задач до и после, значения Android resource ID и владельца по API. Для удаления передайте название подготовленной задачи в `target_to_delete` и начните с экрана её деталей. Сценарий S05 содержит пример.

## Результаты и диагностика

- `artifacts/ai_mobile/<run_id>/summary.json` и `summary.csv` содержат сводку по выбранным сценариям. Доля успеха считается от запланированных тестов, а завершение агента от фактически начатых. Один прогон описывает поведение в этих условиях.
- В `<run_id>/<scenario_id>` сохраняются manifest, траектория JSONL, итог независимой проверки и скриншоты до и после действий. При ошибках раннера добавляется `diagnostics.txt`. В траектории указаны задержки, безопасные повторы инференса, usage и доступные метрики. TTFT при обычном запросе остаётся `null`.
- `allure serve artifacts/ai_mobile/allure-s02` открывает отчёт с шагами, ответами, скриншотами и проверками. Для последовательных прогонов используйте разные каталоги Allure, поскольку pytest очищает выбранный каталог при запуске.
- Артефакты хранятся локально до ручной очистки. Удаляйте каталоги прогонов, когда сравнительные проверки закончены. Для отключения сохранения PNG в траектории и Allure задайте `AI_MOBILE_REPORTING__SAVE_SCREENSHOTS=false`. Модель продолжит получать PNG по локальному API.
- По умолчанию Langfuse выключен. Для локального сервера установите `langfuse==4.18.0`, задайте `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` и `AI_MOBILE_REPORTING__LANGFUSE_ENABLED=true`. В Langfuse передаются идентификаторы прогонов, типы действий, тайминги, usage и оценки. [Документация Langfuse](https://langfuse.com/docs/observability/sdk/overview)

Агент останавливается при смене пакета, неподдерживаемой геометрии, превышении лимита или серии одинаковых действий без видимого результата. Проверки после остановки фиксируют состояние TaskFlow. Если ответ Appium потерян после отправки действия, раннер не повторяет его и проверяет итог через самостоятельный verifier.
