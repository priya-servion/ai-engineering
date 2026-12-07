namespace RagApi.Services;

/// <summary>
/// Splits text into overlapping chunks. Tries to cut at a paragraph break,
/// then a line break, then a space, so chunks don't end in the middle of a word.
/// </summary>
public static class TextChunker
{
    public static List<string> Split(string text, int chunkSize, int overlap)
    {
        var chunks = new List<string>();
        text = text.Replace("\r\n", "\n").Trim();
        var start = 0;

        while (start < text.Length)
        {
            var end = Math.Min(start + chunkSize, text.Length);
            if (end < text.Length)
            {
                var minCut = start + chunkSize / 2;
                var cut = text.LastIndexOf("\n\n", end, end - start, StringComparison.Ordinal);
                if (cut <= minCut) cut = text.LastIndexOf('\n', end - 1, end - start);
                if (cut <= minCut) cut = text.LastIndexOf(' ', end - 1, end - start);
                if (cut > minCut) end = cut;
            }

            var chunk = text[start..end].Trim();
            if (chunk.Length > 0) chunks.Add(chunk);
            if (end >= text.Length) break;

            // step back by the overlap, starting on a word boundary
            var space = text.IndexOf(' ', Math.Max(end - overlap, start + 1));
            start = space > 0 && space < end ? space + 1 : end;
        }

        return chunks;
    }
}
