# Ideas for later

From the failures on real bugs, in the order in which I would try them. They were not built before `v1.0.0`, because a change after a look at the main set would make its numbers worthless.

1. **A faster model for the writer.** Most stops on real bugs are the 20 minutes. The gateway can call a hosted model, but it is not deployed, and `fix.yml` does not ask it for a token yet.
2. **One test for each case in the issue.** The wrong pull request of the main set fixed the first of several cases in the report.
3. **Check that the failing test reached the code.** One test called a program that does not exist there, and its empty output looked like the bug. A coverage report would show that the code in question never ran.
4. **Let the second model remove what the issue does not ask for.** One right fix was refused because the test wanted a line without a space that had always been there.
5. **Spend the time where it helps.** Two questions about the documentation take one or two minutes on a real project, before there is any fix.

Other ideas:

- Train a small model on run records to rank likely files. It needs a GPU and hours of attention.
- Support pnpm and Yarn.
- Let a maintainer answer a question in the issue and continue the same run.
