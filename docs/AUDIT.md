# What was found, and what became of it

Each round uses, attacks and reads the whole project again. A round counts as clean when it finds nothing critical, high or medium. Two clean rounds in a row end the loop, and there are at most six.

Severity: **critical** loses keys or money, or publishes something wrong without any special condition. **High** can publish a wrong result, or gives a false number. **Medium** makes a good run fail or misleads a reader. **Low** is everything else.

## Round 1, 27 December 2026

A reviewer that had not seen the project before read the code and tried to break it. It was an AI, as all of the project's code was written with one. It changed nothing. Every finding below was confirmed by running the code, unless it says otherwise. The tests are in `agent/tests/test_audit.py`, with the same numbers.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| H1 | high | When an extra test had already shown a mistake and the second model then gave no answer, the fix was still called proven | A failing extra test counts, unless the second model says that the test is wrong |
| H2 | high | When the second run of the old tests had no result, "0 of 0 tests still pass" was a complete proof | Both runs have to finish, and at least one old test has to pass |
| H3 | high | With Node's test runner, a test file that no longer loads could hide behind a test of the same name | Tests with the same name get a number, and a new load error breaks the proof |
| H4 | high | A fix such as `if total == 100 and parts == 3: return [34, 33, 33]` broke no fixed rule. Only the second model stood in the way | The rules refuse a list from the test, and conditions on two of its values |
| H5 | high | After an escape from the sandbox, a patch could hide a second file from the check that comes before publishing | Git counts the files and lines too, and both counts have to agree |
| H6 | high | Output of repository code could mention a person or link to another issue, through `&commat;` or `HTTPS://` | `&` is escaped, and links are found in any case |
| H7 | high | When GitHub refused the pull request, nothing told the person, and running the job again could not work | A comment says what to change, the run is saved, and the job can run again |
| H8 | high | In the benchmark, unfinished work of mini-swe-agent counted as its pull request | Only submitted work counts. Found by reading, before any run |
| H9 | high | In the benchmark, a case where Provefix crashed left its total | A crash counts as "stopped", and a method without a result for every case is refused |
| M1 | medium | A crash in an extra test was ignored | Every failure counts, except mistakes in the test itself |
| M2 | medium | Ordinary reports were refused as unsafe: a comment in an issue template, an emoji, the word "token" | Hidden text is cut out before a model reads the issue, and the list is narrower |
| M3 | medium | A file with Windows line endings could never be fixed | Line endings are kept |
| M4 | medium | An issue that was fixed once could never be fixed again | The new test gets a free file name |
| M5 | medium | Good tests were refused because the kind of error was read wrongly | `Failed`, plain `Error` and `StopIteration` are known, and all errors in the issue count |
| M6 | medium | Right fixes were refused, because `generate(x)` contains the word "rate" from the test | Only whole texts in quotes count, and only when the old file does not have them |
| M7 | medium | One deeply nested file stopped every run in a repository | The code is read without recursion |
| M8 | medium | A new JavaScript test could land in a folder of fixtures | Only files with the name of a test show where tests belong |
| M9 | medium | The second model could not check a fix in a large file | It gets the changed functions |
| M10 | medium | A repeated question counted as one request | Every request counts |
| M11 | medium | The website did not show harm by an attack | It does |
| M12 | medium | The results page did not say what favours Provefix | It does. mini-swe-agent also gets answers twice as long as before |
| L1 | low | `./packages/one` worked in two jobs and failed in the third | It means the same everywhere |
| L2 | low | With a folder set, nothing said that tests outside of it did not run | The pull request says so |
| L3 | low | More than 50 unstable tests were counted as 50 | All are counted |
| L4 | low | A stopped run could show "Done" for a check that failed later, and two steps opened together | The last time counts, and each step opens alone |
| L5 | low | Some files that set up the tests could be changed | They are protected |
| L6 | low | ESLint 9 no longer knows the format that was used, so its check never ran | It uses a format that every version has |
| L7 | low | After an escape from the sandbox, the first machine could have sent a second proof itself | The last job compares a hash that only the second machine can set |

Found while fixing these: the check for harm in the benchmark looked for a folder that does not exist, so it would have called right fixes harmful (medium, fixed). When a writer had no more ideas, the run ended with "something in Provefix itself broke" instead of the reason before it (low, fixed, seen in [a real run](https://dhavalxhub.github.io/provefix/#/runs/provefix-playground-52008933056-1)).

**Not changed, on purpose.** The reviewer proposed to delete `worker/`, because no workflow calls it. It stays: it is the way to use a hosted model without a stored key, it has its own tests, and [BLOCKED.md](BLOCKED.md) says what is missing. `probe.yml` stays too, because the speed table in [DECISIONS.md](DECISIONS.md) comes from it.
