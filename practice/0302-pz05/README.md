# ПЗ 5 МДК 03.02. Поставка mini-poll

Самостоятельная консольная поставка для локального опроса пяти регистров VirtualPLC.
Клиент и симулятор работают на 127.0.0.1 внутри контейнера. Используются PollingEngine,
InMemoryBus и Database из mini-scada. Архив содержит все отсчёты, без фильтрации.
Веб-интерфейс и реальный контроллер для запуска не нужны.

## Сборка из чистого клона

Bash, Docker Engine 29.1.2, Linux amd64. Из корня чистого клона версии сдачи
(для исходной сборки использован 230172a). Образ Python закреплён по digest в
runtime.lock. В нём CPython 3.12.16 и libsqlite3-0 3.46.1-7+deb13u2. Сторонних
пакетов Python нет. Модули проекта перечислены в build.py и фиксируются коммитом.

```bash
lab=practice/0302-pz05
image=$(cat "$lab/runtime.lock")
docker run --rm -v "$PWD:/work" -w /work "$image" sh "$lab/verify.sh"
sha256sum -c "$lab/results/SHA256SUMS"
```

[Стадия в CI](../../.github/workflows/ci.yml) зависит от test и polling-analysis.
При сбое проверки архивы не публикуются. [Запуск](https://github.com/lakuhome/mini-scada/actions/runs/51400522449)
сохранил артефакт mini-poll-linux-amd64 с двумя tar.gz и SHA256SUMS.
Получить сведения о запуске можно командой python practice/0302-pz05/ci_result.py 51400522449.
После окончания срока хранения артефакта для установки используйте сборку выше.

## Чистая установка и обслуживание

Все проверки выполняются внутри нового одноразового контейнера. Установщик
предназначен для чистой среды Linux из runtime.lock. Для совместимости и проверки
архива заранее ставится отдельная утилита sqlite3. Рабочая БД проекта не используется.
В контейнер копируются архивы, их суммы и проверочный сценарий без рабочего дерева.

```bash
target=$(docker run -d "$image" sleep infinity)
docker exec "$target" sh -c 'apt-get update && apt-get install -y --no-install-recommends sqlite3'
docker exec "$target" mkdir /tmp/delivery
for f in mini-poll-1.0.0.tar.gz mini-poll-1.1.0.tar.gz SHA256SUMS "$lab/service.sh"; do
    docker cp "$f" "$target:/tmp/delivery/"
done
docker exec "$target" bash /tmp/delivery/service.sh
docker cp "$target:/tmp/delivery/results" ./mini-poll-results
docker stop "$target"
```

В service.sh установка выполняется командой sh 1.0.0/install.sh после проверки сумм
и извлечения пакета. Для ручной установки вместо service.sh в чистом контейнере
в /tmp/delivery выполните sha256sum -c SHA256SUMS, затем tar -xzf mini-poll-1.0.0.tar.gz,
sh install.sh и runuser -u scada-svc -- mini-poll. При обновлении распакуйте второй
архив в отдельный каталог и запустите его install.sh. Версия 1.1.0 добавляет число
тегов к итоговой строке. Конфигурация создаётся только при отсутствии файла.

- /etc/mini-poll.json принадлежит scada-ops, группа scada-svc, режим 0640.
  Параметр samples — целое от 1 до 20, по умолчанию 1. Неверный ввод даёт код 2.
- /var/lib/mini-poll принадлежит scada-svc, режим 0700. База history.db работает в WAL.
  При обслуживании между запусками SQLite выполняет .backup и .restore.
  Сценарий сверяет полные дампы через cmp и выполняет PRAGMA integrity_check.
- /usr/local/bin/mini-poll принадлежит root, режим 0755. Установка и обновление
  выполняются root, опрос запускается от scada-svc. Учетные записи без интерактивного входа.

[Ожидания до запуска](plan.md) и [протоколы](results). Нумерация r1–r7 соответствует
рисункам отчёта. В r2 также зафиксирована совместимость. Для повторного опыта
создайте новый контейнер. Число строк и настройки воспроизводятся, времена
измерений и хеши дампов меняются между опытами.
