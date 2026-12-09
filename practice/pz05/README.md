# МДК 01.04 · ПР № 5

Сценарий проверки порога с корня репозитория в PowerShell:

    python -m practice.pz05.reproduce
    $LASTEXITCODE

На исходном 568e17f сценарий завершается кодом 1. После исправления — кодом 0.
Для просмотра исходного дефекта используйте отдельную копию указанной версии
с добавленным файлом reproduce.py. В pdb точка останова ставится на строку
с выражением `abs(tag.value - last_value) >= self.threshold`. Команды
`where`, `args` и `p (tag.value, last_value, self.threshold)` выводят стек
и данные. Для второго снимка добавьте к этой точке условие
`condition 1 tag.value == 800` и выведите результат сравнения командой
`p abs(tag.value - last_value) >= self.threshold`.

Из корня репозитория в Ubuntu x86-64 с GNU GCC, Python и GDB:

    mkdir -p .pz05-materials/build
    gcc -c -g -fPIC practice/pz05/reference.S -o .pz05-materials/build/deadband.o
    gcc -O0 -g -fPIC -shared practice/pz05/caller.c .pz05-materials/build/deadband.o -o .pz05-materials/build/debug.so
    gcc -O2 -g -DNDEBUG -fPIC -shared practice/pz05/caller.c .pz05-materials/build/deadband.o -o .pz05-materials/build/release.so
    python3 practice/pz05/ffi_demo.py .pz05-materials/build/debug.so
    python3 practice/pz05/ffi_demo.py .pz05-materials/build/release.so
    gdb -q -batch -x practice/pz05/observe.gdb --args python3 practice/pz05/ffi_demo.py .pz05-materials/build/debug.so
    gdb -q -batch -x practice/pz05/observe.gdb --args python3 practice/pz05/ffi_demo.py .pz05-materials/build/release.so

Файл reference.S — демонстрационная реализация ассистента. Для личного
результата Р4 требуется собственная реализация студента с тем же прототипом
и повторный прогон двух сборок. Python-сценарий вызывает нативную часть только
в учебном эксперименте.
