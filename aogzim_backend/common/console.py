def use_utf8(*streams):
    """
    Lets a management command print hymn text on a Windows console.

    The default Windows code page is cp1252, which cannot encode the isiZulu
    and chiShona text these commands exist to show — printing a hymn raises
    UnicodeEncodeError and takes the whole command down with it. Switching the
    stream to UTF-8 fixes it where the terminal can cope, and `errors="replace"`
    means an old console degrades to question marks instead of crashing.
    """
    for stream in streams:
        target = getattr(stream, "_out", stream)
        reconfigure = getattr(target, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            # A stream that cannot be reconfigured (a pipe already in text mode,
            # a test capture) is not worth failing the command over.
            pass
