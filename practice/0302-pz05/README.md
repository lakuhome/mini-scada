# МДК 03.02 · ПР № 5

Требуются Docker Engine в режиме Linux-контейнеров и Python 3.11+ на хосте.
Из чистого клона нужной ревизии запустите в PowerShell:

    docker build --label org.opencontainers.image.version=1.0.0 -t mini-scada-pz05:1.0.0 .
    docker build --label org.opencontainers.image.version=1.0.1 -t mini-scada-pz05:1.0.1 .
    docker run --rm mini-scada-pz05:1.0.0 python -m src.main --check
    New-Item -ItemType Directory -Force package | Out-Null
    docker run --rm mini-scada-pz05:1.0.0 python -m pip freeze | Set-Content package/requirements.lock
    docker save mini-scada-pz05:1.0.0 mini-scada-pz05:1.0.1 -o package/mini-scada.tar
    Get-FileHash -Algorithm SHA256 package/mini-scada.tar
    docker load -i package/mini-scada.tar
    python practice/0302-pz05/maintenance.py mini-scada-pz05:1.0.0 mini-scada-pz05:1.0.1

Перед загрузкой сравните SHA-256 с контрольной суммой поставки. Сценарий запускает
пакет в новых контейнерах, сети и томах со случайным префиксом. Настройки читаются
из копии scada.env. Права проверяются на Linux-учётных записях daemon
(чтение эксплуатационной конфигурации) и nobody (процесс сервиса и архив).
Встроенная диагностика проверяется остановкой лабораторного ПЛК. В конце
освобождаются только ресурсы, созданные этим запуском.
