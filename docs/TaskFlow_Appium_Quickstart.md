# TaskFlow Android и Appium Inspector на Windows

Маршрут для первого запуска: подготовить Android SDK, открыть эмулятор, собрать и установить TaskFlow, запустить Appium и найти элемент в Inspector. Для учебного прогона используйте выделенный эмулятор и Demo mode.

## 1. Подготовьте инструменты

Установите [Android Studio](https://developer.android.com/studio), JDK 17, [Node.js LTS](https://nodejs.org/) с npm и [настольный Appium Inspector](https://github.com/appium/appium-inspector/releases). Выберите Windows x64 установщик Inspector для компьютера x64. Требования Node.js и npm сверяйте с версией Appium. [Требования Appium](https://appium.io/docs/en/latest/quickstart/requirements/)

Откройте в Android Studio каталог `mobile-android` репозитория приложения. В **Tools → SDK Manager** найдите **Android SDK Location**. Установите SDK Platform 36.1, Build-Tools 36.0.0, Android SDK Platform-Tools и Android Emulator. Для виртуального устройства используйте системный образ Android 15 (API 35), например AOSP x86_64 на Windows x64. SDK 36.1 нужен для компиляции, API 35 — версия системы в эмуляторе.

Все блоки ниже рассчитаны на PowerShell. Замените примеры путей на свои. Задайте их в рабочем окне и повторите настройки в окне сервера Appium из раздела 6. Переменные `$env:…` действуют в текущем PowerShell и его дочерних процессах.

```powershell
$taskFlowApp = 'D:\automation-practice\app'
$taskFlowPractice = 'D:\automation-practice\practice'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$env:JAVA_HOME = 'C:\Program Files\Microsoft\jdk-17.0.20.8-hotspot'

$adbExe = Join-Path $env:ANDROID_HOME 'platform-tools\adb.exe'
$emulatorExe = Join-Path $env:ANDROID_HOME 'emulator\emulator.exe'
$javacExe = Join-Path $env:JAVA_HOME 'bin\javac.exe'
Test-Path -LiteralPath $adbExe
Test-Path -LiteralPath $emulatorExe
Test-Path -LiteralPath $javacExe
$env:Path = "$env:JAVA_HOME\bin;$env:ANDROID_HOME\platform-tools;$env:Path"

& $adbExe version
& $javacExe -version
node --version
npm.cmd --version
```

Три проверки `Test-Path` должны вывести `True`. Если JDK уже доступен из PowerShell, `where.exe javac` покажет путь к компилятору. Для `JAVA_HOME` используйте корневую папку JDK, внутри которой находится `bin\javac.exe`. Аналогично `ANDROID_HOME` указывает на корень SDK. В примерах ADB вызывается по полному пути, чтобы использовать экземпляр из выбранного SDK.

## 2. Запустите Android

**Эмулятор.** Через **Tools → Device Manager → Create virtual device** создайте Pixel 6 с образом API 35. Дайте профилю имя, например `TaskFlow_API35`. Запустите его кнопкой **▶** в Device Manager. Для запуска командами посмотрите точное имя профиля в рабочем PowerShell:

```powershell
& $emulatorExe -list-avds
```

В отдельном PowerShell выполните следующий блок с именем из списка. Оставьте это окно открытым, пока эмулятор работает.

```powershell
$avdName = 'TaskFlow_API35'
$emulatorExe = Join-Path $env:LOCALAPPDATA 'Android\Sdk\emulator\emulator.exe'
& $emulatorExe -avd $avdName
```

Если SDK расположен в другом каталоге, укажите путь к `emulator.exe` из своего SDK. Синтаксис команд относится к исполняемому файлу из Android SDK. [Запуск Android Emulator](https://developer.android.com/studio/run/emulator-commandline)

**Телефон по USB.** Включите параметры разработчика и USB-отладку. Подключите телефон кабелем, разблокируйте его и подтвердите запрос на доверие компьютеру. Для упражнений используйте тестовое устройство.

После появления домашнего экрана в рабочем PowerShell проверьте устройство:

```powershell
& $adbExe devices -l
$udid = 'emulator-5554'
& $adbExe -s $udid shell getprop sys.boot_completed
& $adbExe -s $udid shell echo ok
```

В `$udid` скопируйте **первый столбец** нужной строки со статусом `device`. Для телефона это будет его серийный номер, для эмулятора — строка вроде `emulator-5554`. Ожидаемые ответы последних команд — `1` и `ok`. Если устройств несколько, параметр `-s $udid` направляет команды на выбранное. [Документация ADB](https://developer.android.com/tools/adb#query)

## 3. Соберите и установите TaskFlow

В рабочем PowerShell из раздела 1 перейдите в Android-проект и соберите debug APK через Gradle Wrapper:

```powershell
Set-Location (Join-Path $taskFlowApp 'mobile-android')
.\gradlew.bat assembleDebug
```

После `BUILD SUCCESSFUL` проверьте APK и установите его на выбранное устройство:

```powershell
$apkPath = Join-Path $taskFlowApp 'mobile-android\app\build\outputs\apk\debug\app-debug.apk'
Get-Item -LiteralPath $apkPath
& $adbExe -s $udid install -r $apkPath
```

Ожидаемый результат установки — `Success`. Параметр `-r` обновляет существующий пакет с сохранением данных приложения. Если Android отклонил обновление из-за подписи, используйте отдельное тестовое устройство или APK с подходящей подписью.

## 4. Найдите package и Activity

После установки выполните в рабочем PowerShell:

```powershell
$package = 'com.taskflow.app'

& $adbExe -s $udid shell pm list packages | Select-String -SimpleMatch "package:$package"
& $adbExe -s $udid shell pm path $package
& $adbExe -s $udid shell cmd package resolve-activity --brief $package
```

Ожидайте `package:com.taskflow.app`, путь к установленному `base.apk` и компонент `com.taskflow.app/.MainActivity`. Перед косой чертой указан package. `.MainActivity` — сокращённое имя Activity в этом пакете, её полное имя — `com.taskflow.app.MainActivity`. Если проверяете другую сборку, возьмите `applicationId` из `mobile-android/app/build.gradle.kts` и launcher Activity с `MAIN` и `LAUNCHER` из `mobile-android/app/src/main/AndroidManifest.xml`.

Откройте TaskFlow и проверьте Activity на переднем плане:

```powershell
& $adbExe -s $udid shell am start -n 'com.taskflow.app/.MainActivity'
& $adbExe -s $udid shell dumpsys activity activities |
    Select-String 'mResumedActivity|topResumedActivity'
```

Если в выводе появился `com.android.launcher3`, на переднем плане домашний экран. Если фильтр вернул пустой вывод, запустите `dumpsys` без фильтра и поищите имя пакета. Для поля `appActivity` в Inspector берите launcher Activity из `resolve-activity`.

## 5. Выберите режим приложения

**Demo mode для первого занятия.** На экране входа или Dashboard откройте шестерёнку **Connection settings**, включите **Demo mode** и нажмите **Save**. Розовый баннер подтверждает включение. Для ручной проверки подойдёт встроенный учебный аккаунт `demo@taskflow.local` с паролем `taskflow-demo`. Учётная запись предназначена для локального Demo mode. Задачи и авторизация Demo хранятся в памяти до завершения процесса или переключения режима.

**Real mode для работы с локальным стендом.** Запустите Compose из корня репозитория приложения в отдельном PowerShell:

```powershell
Set-Location 'D:\automation-practice\app'
docker compose up -d --build
docker compose ps
Invoke-RestMethod 'http://localhost:8000/health'
```

В **Connection settings** выключите Demo mode. Для эмулятора настройте **API base URL** `http://10.0.2.2:8000/`. При подключении по USB к тому же локальному стенду выполните в рабочем PowerShell `& $adbExe -s $udid reverse tcp:8000 tcp:8000` и используйте `http://127.0.0.1:8000/` в приложении. **Allowed authentication origin** должен точно совпадать со значением из настроек backend. Для стандартного TaskFlow это `http://localhost:5173`. Входите под аккаунтом тестового стенда.

## 6. Запустите Appium Server

В окне **Server** повторите настройку `ANDROID_HOME` и `JAVA_HOME` из раздела 1. При первой установке выполните `npm.cmd install -g appium`. Затем проверьте установку:

```powershell
appium.cmd --version
appium.cmd driver list --installed
```

Если в списке отсутствует `uiautomator2`, выполните `appium.cmd driver install uiautomator2`. Проверьте драйвер, затем запустите сервер:

```powershell
appium.cmd driver doctor uiautomator2
```

Если обязательные проверки прошли, запустите сервер в этом же окне и оставьте его открытым:

```powershell
appium.cmd --address 127.0.0.1 --port 4723
```

В рабочем PowerShell проверьте, что сервер готов:

```powershell
(Invoke-RestMethod 'http://127.0.0.1:4723/status').value.ready
```

Ожидаемый ответ — `True`. В этом окне можно сверить `adb devices`, а в окне Server смотреть журнал запросов. [Проверка UiAutomator2](https://appium.io/docs/en/latest/quickstart/uiauto2-driver/#validating-the-install)

## 7. Подключите Appium Inspector

Завершите активную Python-сессию и откройте **Appium Inspector**. На вкладке **Appium Server** заполните поля:

| Поле | Значение |
|---|---|
| Remote Host | `127.0.0.1` |
| Remote Port | `4723` |
| Remote Path | `/` |
| SSL | выключен |

В **JSON Representation** откройте редактирование и вставьте блок. Замените `appium:udid` на значение именно своего устройства. Для другой сборки поменяйте также package и Activity.

```json
{
  "platformName": "Android",
  "appium:automationName": "UiAutomator2",
  "appium:udid": "emulator-5554",
  "appium:appPackage": "com.taskflow.app",
  "appium:appActivity": "com.taskflow.app.MainActivity",
  "appium:noReset": true,
  "appium:settings[disableIdLocatorAutocompletion]": true
}
```

`noReset` сохраняет текущее состояние приложения при создании сессии. Для проверки входа выйдите из профиля кнопкой **Sign out**, когда это необходимо. Настройка `disableIdLocatorAutocompletion` позволяет искать короткие Compose `resource-id` в том виде, в котором их показывает дерево. [Настройка UiAutomator2](https://github.com/appium/appium-uiautomator2-driver/blob/master/docs/reference/settings.md#disableidlocatorautocompletion)

Нажмите **Start Session**. При успехе появятся скриншот, дерево Android и атрибуты выбранного узла. [Руководство Appium Inspector](https://appium.github.io/appium-inspector/latest/getting-started/)

1. Перейдите к экрану входа. На скриншоте или в дереве выберите поле **Email**.
2. Посмотрите у него `resource-id`, `content-desc`, `text` и `class`. На этом экране TaskFlow документирует `login_email_input` как ID поля.
3. Откройте поиск Inspector, выберите стратегию **ID** и введите фактическое значение из дерева. Для поля Email ожидается одно совпадение. Проверьте, что подсвечено именно поле ввода.
4. На Dashboard аналогично проверьте текстовый заголовок **Your tasks** стратегией **XPath**. Для виджета с `class=android.widget.TextView` и `text=Your tasks` выражение — `//android.widget.TextView[@text="Your tasks"]`. При переводе заголовка потребуется новый текст.
5. Нажмите **Quit Session**. В журнале Appium запрос `DELETE /session/…` со статусом `200` подтверждает закрытие сессии. Сервер можно оставить открытым для следующего запуска.

## 8. Проверьте Python-клиент, когда он понадобится

Inspector подключается к Appium Server самостоятельно. Для запуска `session_check.py` или мобильных тестов перейдите в репозиторий тестов и используйте его Python. README проекта рассчитан на Python 3.12. Строку создания окружения выполняйте для нового checkout, где `.venv` ещё нет.

```powershell
Set-Location $taskFlowPractice
if (-not (Test-Path -LiteralPath '.\.venv\Scripts\python.exe')) {
    py -3.12 -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install Appium-Python-Client
.\.venv\Scripts\python.exe -c "from appium import webdriver; print('Python client OK')"
```

В том же PowerShell, где заданы `$udid` и `$package`, назначьте переменные для учебного `session_check.py`. Запускайте файл после его создания и закрытия сессии Inspector.

```powershell
$env:ANDROID_UDID = $udid
$env:TASKFLOW_PACKAGE = $package
$env:TASKFLOW_ACTIVITY = 'com.taskflow.app.MainActivity'
.\.venv\Scripts\python.exe .\session_check.py
```

В ожидаемом выводе есть ID сессии, пакет и Activity, а в журнале Appium видны создание и закрытие сессии.

## Если запуск остановился

| Симптом | Что проверить |
|---|---|
| ADB показывает пустой список | Дождитесь загрузки эмулятора. Для телефона проверьте кабель и USB-отладку. Выполните `where.exe adb`, если через `PATH` находится другой экземпляр ADB |
| ADB показывает `unauthorized` | Разблокируйте телефон и подтвердите доверие компьютеру |
| ADB выводит `device`, но `shell echo ok` зависает | Прервите команду через **Ctrl+C**. Попробуйте `& $adbExe -s $udid reconnect`, снова проверьте `devices -l` и `shell echo ok` |
| После переподключения остаётся `offline` | Закройте активные сессии. Попробуйте `& $adbExe kill-server` и `& $adbExe start-server`. Если не помогло, остановите эмулятор и выберите **Cold Boot** в Device Manager. Холодный запуск сбрасывает состояние Demo в памяти |
| Device Manager пишет `already running as process …` | Закройте окно этого эмулятора и убедитесь, что указанный процесс завершился. Только после этого запускайте **Cold Boot** |
| Doctor сообщает, что `ANDROID_HOME` или `JAVA_HOME` отсутствуют | Задайте пути в окне запуска Appium, проверьте наличие файлов из раздела 1 и снова запустите Doctor |
| Установка прошла, но `appium.cmd` не находится | Проверьте `npm.cmd list -g appium --depth=0` и `npm.cmd prefix -g`. Каталог глобальных команд npm должен быть доступен через `PATH` |
| Inspector пишет `automationName is required` | Проверьте написание ключа `appium:automationName` в JSON и значение `UiAutomator2` |
| Inspector пишет, что устройство не найдено | Сверьте `appium:udid` с первым столбцом `devices -l`, включая все цифры |
| Не удалось запустить Activity | Снова проверьте пакет через `pm path` и launcher Activity через `resolve-activity`. Сверьте их с JSON |
| В дереве есть ID, а поиск его не находит | Проверьте, что открыт нужный экран, обновите дерево и проверьте настройку коротких ID из раздела 7 |
| Inspector не может подключиться к серверу | Проверьте `/status` из рабочего PowerShell и адрес, порт и путь в Inspector |

[Документация тестового проекта](../README.md)
