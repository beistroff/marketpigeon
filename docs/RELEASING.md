# Releasing

The version comes from the git tag (setuptools-scm), so no file needs a bump. Versions follow SemVer, still `0.y.z`: `z` for small fixes, `y` for new features or removed commands.

1. Merge the pull request once CI is green.
2. Create the release; GitHub tags `main` and publishes the notes:

   ```bash
   gh release create vX.Y.Z --target main --title "vX.Y.Z" --notes-file <path-to-notes.md>
   ```

3. Check it in a clean environment:

   ```bash
   uvx --from git+https://github.com/beistroff/marketpigeon@vX.Y.Z pigeon snapshot BTC --format telegram
   ```
