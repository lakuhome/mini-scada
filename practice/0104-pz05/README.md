# МДК 01.04, ПЗ 5. Проверка порога DeadbandFilter

Linux x86-64, Python 3.12, GCC, GNU as, GDB, binutils. Все команды из корня проекта.
Для приложения достаточно Python. Нативный код используется только в опыте.

```sh
python -m pip install -r requirements.txt
python -m pytest -q
export PYTHONPATH=.
for n in 1 2 3; do python practice/0104-pz05/repro.py nan; done
python practice/0104-pz05/repro.py 80
```

Для сравнения в чистом клоне версии сдачи разверните базовую версию в отдельной папке.
Команды не меняют исходники текущей ветки.

```sh
old=$(mktemp -d)
git archive 568e17f | tar -x -C "$old"
cp practice/0104-pz05/repro.py "$old/"
cp src/tests/test_deadband.py "$old/src/tests/"
(cd "$old" && for n in 1 2 3; do python repro.py nan; done)
(cd "$old" && python -m pytest -q src/tests/test_deadband.py)
(cd "$old" && python -m pdb repro.py nan)
```

В pdb поставьте условную точку на проверке порога, затем посмотрите кадр второго измерения.

```text
b src/core/deadband.py:17, threshold != threshold
c
p threshold, threshold < 0
n
n
p self.threshold
b src/core/deadband.py:35
c
where
p tag.id, last_value, tag.value, self.threshold
p last_quality, tag.quality
p abs(tag.value - last_value) >= self.threshold
q
```

Старый фильтр выдаёт True и False, два теста падают (NaN и +inf).
Исправленный отклоняет нечисловой порог до первого отсчёта. При пороге 80 оба решения True.

## Нативная часть

Входы changed — текущий и предыдущий регистры uint16, расширенные до int,
и неотрицательный целый порог. Качество одинаковое. Результат 0 или 1.
В probe.c к нему прибавляется 1, чтобы отличить коды пропуска и записи от ошибки.
Прогноз для SysV AMD64 приведён в predictions.md.

```sh
cd practice/0104-pz05
sh build.sh
ulimit -c 0
for exe in debug release; do
  ./$exe 80
  ./$exe -1
  gdb -q -batch -ex 'b *changed' -ex 'run 80' -ex bt -ex up -ex 'info args' -ex finish -ex next ./$exe
  objdump -d -M intel --no-show-raw-insn ./$exe | sed -n '/<check>:/,/^$/p; /<main>:/,/^$/p'
done
for t in 80 81; do
  gdb -q -batch -ex 'b *changed' -ex "run $t" -ex 'info registers edi esi edx rsp rbx rbp r12 r13 r14 r15' -ex 'x/a $rsp' -ex finish -ex 'info registers rax rsp rbx rbp r12 r13 r14 r15' ./debug
done
```

На −1 ожидается остановка debug по assert. В release возвращается статус −1.
При запуске GDB в контейнере может потребоваться --cap-add=SYS_PTRACE.
Адреса зависят от сборки и запуска.
