"""One module per dashboard tab. Each exposes render(f, ctx):
    f    the filtered image-level DataFrame (one row per image, with counts)
    ctx  .df (unfiltered), .classes, .source, .sources, .counts_for(path)
To add a tab: create views/my_tab.py with render(f, ctx) and add it to TABS in app.py.
"""
