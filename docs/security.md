# Security

## Sealed sources

[jiami](https://github.com/sctg-development/jiami) encrypts files with age keys, as PNG images. Accepted sources: one image that holds a zip, or a set of
images (files or folder), one for each file of the tree.

```sh
pretty-brochure seal my-brochure -R readers.txt -i ~/keys/me -o public-repository/sealed
pretty-brochure build public-repository/sealed -i ~/keys/me -o out
```

`readers.txt` holds public keys, one on each line: yours, and the one of the GitHub job. `seal`:

- seals **only the files that the description uses**. A note beside them stays at home;
- opens the result and compares it before it removes the old images;
- refuses a file that holds a private key, and a folder that holds anything else than sealed images;
- with `--tree`, seals only what changed. Without it, one zip, whose image is new at each change.

What a public repository still shows: number, size and dates of the images. **What was published once stays readable for ever by its readers**, even after a key
is removed from the list.

## Key

In a file given by `-i`, or in the variable `JIAMI_IDENTITY_KEY`. Never on the command line, never in the repository. Only jiami receives the variable:
FreeCAD, Blender and the browser start with a short environment, without key and without token.

## What is left behind

| Place | Contents | Sealed source |
|---|---|---|
| Temporary folder | opened files | erased at the end, even after an error. A killed program cannot do it |
| `.pretty-brochure/cache` | triangles, so **the shapes of the models** | not used, unless `--cache` is given |
| Results | pictures and text | public by nature |

Never publish a cache, neither as an artifact nor as a cache of GitHub.

A picture shows the product. Before a publication, ask whether a cut view may be seen, and not only whether the model is protected.

## Unknown sources

A description holds no command, paths stay in the folder, a zip is checked, and the page is refused when it holds a program. FreeCAD and Blender, however, read
complex files, and **no isolation is proven**: a model by an unknown person needs a container without network. In a workflow, never give the key to a job started by
a pull request from outside.
