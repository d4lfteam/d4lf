# ProfileSession fronts profile persistence for the profile editor

Profile discovery, load, save (validate and persist), and dirty checking live in `ProfileSession`, which returns result
types instead of raising. The editor only exposes its current model; the profile tab owns every dialog and decides
whether to retry a save with `force=True`. Last-opened-profile persistence goes through an injected store, so
`ProfileSession` has no Qt dependency and is testable without widgets.

Rejected: wrapping the existing editor save path, which would have kept persistence duplicated across two files and the
validation-diff dialog inside the editor.
