using System.Diagnostics;
using Microsoft.Extensions.Options;

namespace RagApi.Services;

/// <summary>
/// The coordinator from the reference article: reads documents, chunks them,
/// gets embeddings from Ollama, stores them in Qdrant, retrieves relevant
/// chunks and builds the prompt for the local LLM.
/// </summary>
public class RagService(OllamaService ollama, QdrantService qdrant, IOptions<RagOptions> options)
{
    private readonly RagOptions _opt = options.Value;

    private const string Template = """
        Answer the question based on the following context:

        {context}

        Question: {question}
        Answer:
        """;

    public QdrantService Store => qdrant;

    public async Task<IngestResult> IngestAsync(string fileName, string text)
    {
        var chunks = TextChunker.Split(text, _opt.ChunkSize, _opt.ChunkOverlap);
        if (chunks.Count == 0) throw new ArgumentException("The document has no text to index");

        var vectors = await ollama.EmbedAsync(chunks);
        var documentId = Guid.NewGuid().ToString();
        await qdrant.AddChunksAsync(documentId, fileName, chunks, vectors);
        return new IngestResult(documentId, fileName, chunks.Count, text.Length);
    }

    public async Task<List<SearchResult>> SearchAsync(string question, int topK)
    {
        var vector = (await ollama.EmbedAsync([question]))[0];
        return await qdrant.SearchAsync(vector, topK);
    }

    public async Task<AskResult> AskAsync(string question, int topK)
    {
        var timer = Stopwatch.StartNew();
        var sources = await SearchAsync(question, topK);
        var context = string.Join("\n\n", sources.Select(s => s.Text));
        var prompt = Template.Replace("{context}", context).Replace("{question}", question);
        var answer = await ollama.GenerateAsync(prompt);
        return new AskResult(question, answer, Math.Round(timer.Elapsed.TotalSeconds, 2), sources);
    }
}
