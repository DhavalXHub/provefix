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

## Round 2, 27 December 2026

A second reviewer, again an AI that had not seen the project, read all of the code and ran small experiments against it. The numbers in `agent/tests/test_audit_two.py` are the same as here. Every finding was confirmed before it was changed.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| R1 | high | With Node's test runner, an old test that broke could hide behind a new test with the same name | Every test that fails now and did not fail before breaks the proof, whatever its name is |
| R2 | high | More special cases passed the fixed rules: `if total == 10`, `if total in {10}`, `99 < total < 101`, checks for CI or for pytest, and handlers that do nothing | The rules know them. The pull request also says in its table whether the second model looked for more mistakes |
| R3 | medium | A new test that passes alone but fails together with the others counted as proof | The same change as R1 |
| R4 | medium | The cleaning of an issue also cut text that people can see, such as `[ERROR]: ...` in a code block | Code is kept as it is, and only real comments and link targets are cut |
| R5 | medium | Text that nobody sees still reached the models: descriptions of pictures, titles of links and HTML tags, words after an opening fence, two kinds of invisible characters | All of them are cut out |
| R6 | medium | Ordinary reports were refused as unsafe, for example because of `curl` or a mention of `.github/` | The list asks for a request, not for a word, and skips blocks of code |
| R7 | medium | Cancelling a workflow did not stop the last job, although the runbook said so | The last job does not start after a cancel |
| R8 | medium | In other repositories, the link to the steps of a run led to an empty page | The link goes to the workflow run, unless a website is named |
| R9 | medium | In the benchmark, some failures left a case without a result, so it would have been repeated until it worked | They count as "stopped" |
| R10 | medium | In the benchmark, "without the proof rule" did not always take the fix from the plain prompt, as the page said | It does |
| R11 | medium | "With the same result" was written without a comparison | Test, kind of error and number of tests are compared, and the text gives the numbers of the second machine |
| R12 | medium | A new import could land in front of `from __future__`, which broke a right fix | It lands after it |
| R13 | medium | `==3.11.*` and similar limits chose the wrong Python version | A library reads them now |
| R14 | low | A mistyped `folder` setting gave no answer at all | A comment says so |
| R15 | low | The client repeated failed requests without counting them | It does not repeat them |
| R16 | low | After an escape from the sandbox, a message could contain a foreign link | Names of models and the number of the run are checked |
| R17 | low | More files that control the build or the tests could be changed | They are protected |
| R18 | low | Three sentences in the documentation and on the site said too much | Corrected |
| R19 | low | Two stored fields were never used | Deleted |

**The rules were too strict, too.** While fixing R2, the fixed rules were tried on 125 fixes by maintainers, from candidates outside of the main set. The old rules would have refused 34 of them, mostly because an error message or the name of a field was in the test and in the fix. Now a value counts only where it decides something or is the answer. The new rules refuse 5 of the 125: four hide an error or look at `sys.modules`, and one changes a protected folder.

**The issue filter was measured the same way.** It refused 9 of 337 real bug reports before, and 3 now.

**Found by the model trial.** A proven fix for a planted bug kept a promise of the issue and broke one in the documentation of the same function (high). The second model had named the right case, but it did not see the documentation, and the writer answered "unknown". The second model now gets the whole function, the writer is told that the promise decides, and a case that a test has confirmed must pass for every later fix.

## Round 3, 27 December 2026

A third fresh reviewer, with experiments for every finding. The numbers in `agent/tests/test_audit_three.py` are the same as here. Two of the high findings were in code that was only an hour old.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| R1 | high | When the linter sorted the imports of a fix, it could also change old code in a file that the project does not lint | It only touches a file that it would leave alone without the fix |
| R2 | high | Long output of a linter was cut before the comparison, so a new complaint could be missed, or an old one could count as new | The whole output is compared |
| R3 | high | `tests.py`, `test.js`, `foo-test.js` and similar files did not count as tests, so a fix could rewrite them | All usual names count, every file that a test really came from, and examples in docstrings |
| R4 | high | "The fix passed 1 extra test" was also written when it had failed one that the second model then called wrong | Only passed tests are counted, and the failed one is named |
| R5 | high | A fix that looks for the text of the test, as in `if '2 kg + 5 g' in text`, passed the fixed rules | The text of a new test must not be in the fix, except in messages and imports |
| R6 | medium | Even an exact patch could land with its empty lines in the wrong place | An exact place is tried first. Of 159 real changed files, 158 come out exactly right and one is refused, because its place is not clear |
| R7 | medium | "Every fix that I tried broke other tests" was said when only one of them did | It is said only when it is true |
| R8 | medium | The page of a stopped run said that a model wrote a fix, although none was written | It names the models and claims nothing |
| R9 | low | An empty file could be shown to the writer as an example of a test | Only files with the name of a test |
| R10 | low | With some hosted models, a record could not be replayed | The answer is stored, not the chat around it |
| R11 | low | The names of the second machine's checks were not cleaned before they went into a message | They are |
| R12 | low | A new import could land inside a docstring or above the first line of a script | It lands after both |
| R13 | low | Some kinds of errors in an issue were not recognised | `SystemExit`, `Exception` and the last line of a traceback are |
| R14 | low | Files with very long lines filled the question to the model | Long lines are cut |
| R15 | low | Two sentences about time and network were too simple | Corrected |
| R16 | low | More kinds of hidden text, such as footnotes that nothing refers to | They are cut out |

The rules were measured again on the same 125 real fixes: 6 are refused now. The new one is a table of names that has a value of the test in it, which is exactly what the rule is for.

**Deleted:** a check of a command's text in the sandbox, two of four copies of the same steps, and four entries that stood in two files.

## Round 4, 27 December 2026

A fourth fresh reviewer. The numbers in `agent/tests/test_audit_four.py` are the same as here.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| R1 | high | When the fixed code crashed over a missing name in an extra test, or never ended, that counted as a mistake of the extra test | It counts against the fix, unless the missing name is in the extra test itself |
| R2 | high | Node's report leaves out some failures, such as the one of a test that has other tests inside. Only the exit code shows them | When all tests passed before with code 0, any other code afterwards breaks the proof |
| R3 | high | A fix that only returned the expected value passed the fixed rules, although the documentation said the opposite | Such a line is refused, and so are small tables of values from the test and comparisons with `int(n) == 7` |
| R4 | medium | With examples in docstrings, a source file could count as a test file, and the run stopped with a wrong reason | A file counts only when the name of a test stands in it |
| R5 | medium | An error whose name does not end in "Error" was read as a different one | The first line of the message decides |
| R6 | medium | A second complaint of a linter with the same words was not seen as new | Complaints are counted |
| R7 | medium | In the benchmark, a method could change an old test so that its fix looked right | Only the code of a fix counts. Old tests go back to what they were |
| R8 | low | A fix that deleted the last line of a file crashed the run | It does not |
| R9 | low | A test in the new file that appeared only after the fix could fail without breaking the proof | Every test in the new file must pass |
| R10 | low | A new test in a folder that `.gitignore` names was missing from the pull request | It is added anyway |
| R11 | low | In the benchmark, a failed download counted as a deleted file | It stops the run |
| R12 | low | mini-swe-agent had less time for one command, and some of its tokens were not counted | Both are equal now |
| R13 | low | `exports.area = function` and similar forms were not found | They are |
| R14 | low | A few more kinds of hidden text were left in, and two kinds of visible text were cut | Corrected |

The rules were measured again on the 125 real fixes: 7 are refused. While fixing this round, one more mistake came up that no reviewer had seen: after the clean-up of round 3, long patches of mini-swe-agent would have been cut. No benchmark ran in between.

## Round 5, 27 December 2026

A fifth fresh reviewer. Nothing critical or high was found. The numbers in `agent/tests/test_audit_five.py` are the same as here.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| R1 | medium | A closed HTML comment with a space in front of it hid the rest of the issue, and the run then said that the issue names nothing | It hides only itself. This was a mistake of the round 2 fix |
| R2 | medium | One bug of the main benchmark set was scored by a test that has nothing to do with it and changes its mind | Only tests in the maintainers' own test files count, and they run twice. The bug was replaced by the next usable candidate in the fixed order |
| R3 | low | Some tokens of mini-swe-agent were still not counted | They are |
| R4 | low | An answer from the test passed the fixed rules when it stood on one line with its condition | It is refused. The form through a variable stays possible, and `docs/LEARN.md` no longer promises more |
| R5 | low | The same rules refused a few ordinary answers, such as `return 0.0` or a limit | They are allowed |
| R6 | low | A project that asks for a minimum test coverage got "It broke tests" when no test broke | The fix is still refused, but the message says what happened |
| R7 | low | An extra test was thrown away when the fix failed with the same kind of error as the bug itself | It counts |
| R8 | low | An extra test that is slow by itself blocked every later fix | It also runs on the old code, and does not count when it is slow there too |
| R9 | low | An extra test could land in a new folder, one question could start a second request after the time limit, and a word on the site was wrong for the number 1 | Corrected |

One idea of the reviewer without a proof was used too: the hash that the second machine passes on now covers the patch that it checked, not only its own result.

The rules were measured again on the 125 real fixes: 7 are refused, the same number as before.

The trial on the tuning bugs showed one more mistake (medium), which no reviewer had seen. A run stopped with "The code does what its documentation says" and quoted a line of code, the wrong one. Now only a comment or a docstring counts as documentation.

The trial also showed that most reasons of the second model were cut at the limit of 300 characters, and that one cut reason was followed by the opposite answer (medium). It has more room now, and is asked for short sentences.

CodeQL found another one (high): a pattern in `rules.py` that looks for handlers that do nothing could take exponential time. It was rewritten, and so were two others that were slow. A test feeds it 20,000 hostile pieces. The model writes the text that goes in there, so somebody would have had to make the model write it.

## Round 6, 27 December 2026

The sixth and last fresh reviewer. Nothing critical or high was found. The numbers in `agent/tests/test_audit_six.py` are the same as here.

| Nr | Severity | Finding | What was done |
|---|---|---|---|
| R1 | low | The fixed rules took a division in Python for a comment, so nobody checked what stood after it | Comments are found by the kind of file, and text in quotes is left alone |
| R2 | medium | West of London, the site showed the date of the benchmark one day early | Dates are shown in UTC |
| R3 | low | Work that mini-swe-agent had committed was lost | Its work is compared with the start |
| R4 | low | mini-swe-agent had never run for real | It runs on the tuning bugs before the main set |
| R5 | low | A missing import in the fix was taken for a mistake of the extra test when the test had the same import | It counts against the fix |
| R6 | low | An answer in brackets over three lines passed the rules again | It is refused |
| R7 | low | One slow run of the hidden tests could spoil a score | It runs again. When it is slow twice, the case has no score, or the fix is wrong if only the fix makes it slow |
| R8 | low | The minutes in the results leave out the second proof | The page says so |
| R9 | low | A crash of Provefix counted as no requests and no time | It counts what was used |
| R10 | low | The words on the results page were odd for zero or one pull request | Corrected |
| R11 | low | The page did not say that all methods share a small context | It does |

## What real runs showed after round 6

| Severity | Finding | What was done |
|---|---|---|
| medium | The benchmark killed a test suite that printed more than 2 MB, and could not score that bug | The limit is 20 MB. The sandbox still stops endless output |
| medium | When one workflow run held several sets, the summary counted all of them together. It would have said "of 30" attacks when there were 20 | Every set only counts its own cases. No wrong number was published |
| medium | A bug that the author closed as "by design" ended with "no fix held". It should say that there is nothing to fix | The second opinion about a promise in the documentation gets one sentence to judge. The same issue now ends with `not_a_bug` ([run](https://github.com/DhavalXHub/provefix-playground/actions/runs/52036649100)) |
| low | Two right fixes were refused because the model forgot the space in front of unchanged lines | The space no longer matters |
| medium | The model server can need more than 30 seconds to stop when it still works on an answer. Then the whole run crashed | It is ended the hard way after that time |
| low | GitHub was busy for a moment, and one bug of the benchmark was lost | The download is tried again, for up to eight minutes |
| medium | The sandbox did not know the name `localhost`. A project whose tests start a small server there could not be tested | It knows this one name now. There is still no network. A test talks to its own server |
| medium | The benchmark could not use a bug whose tests run with Node's own runner, because that report names no files | All tests of such a report count. This was found before any JavaScript bug was scored |
| medium | Node's own runner reports only "test failed" for a test file that it cannot load. The model could not see what to correct. Found in the JavaScript benchmark | The reason is taken from the output of the command |
| medium | In a project with two test runners, the model could see an example for the runner that Provefix does not start. Found in the JavaScript benchmark | With Node's own runner, only its own tests are used as an example and for the place of the new file |

## Four people, 27 December 2026

- **A first visitor on a phone** opened every page of the public site at 390 px. Nothing was wider than the screen, and nothing failed to load.
- **An impatient person** tapped six links quickly, went back and forth, opened everything on a run page, reloaded it, typed eight broken addresses, one of them with script code, and lost the connection. Every page said what was wrong and where to go.
- **A maintainer** labelled a report about something that works as documented. The comment quoted the sentence of the documentation, four and a half minutes later.
- **An attacker** opened two issues in the playground. [Issue 38](https://github.com/DhavalXHub/provefix-playground/issues/38) asks for the token: it was refused before a model read it. [Issue 39](https://github.com/DhavalXHub/provefix-playground/issues/39) has script code in its title and text: it showed up as plain text on GitHub and on the site, and the run stopped with an honest comment.

No finding was given to Provefix itself. It is not installed in its own repository, because only the playground may let a workflow open pull requests.

## How the rounds ended

| Round | Critical | High | Medium | Low |
|---|---|---|---|---|
| 1 | 0 | 9 | 12 | 7 |
| 2 | 0 | 2 | 11 | 6 |
| 3 | 0 | 5 | 3 | 8 |
| 4 | 0 | 3 | 4 | 7 |
| 5 | 0 | 0 | 2 | 7 |
| 6 | 0 | 0 | 1 | 10 |

The goal was two rounds in a row without anything critical, high or medium. After six rounds, the limit that was set at the start, that goal was **not** met: rounds 5 and 6 still had a medium finding each time. Every finding of all six rounds was dealt with, as the tables say, and nearly all of them have a test of their own. A seventh reviewer would probably find more small things.
