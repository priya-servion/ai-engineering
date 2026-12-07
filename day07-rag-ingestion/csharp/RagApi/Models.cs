namespace RagApi;

public class RagOptions
{
    public string OllamaUrl { get; set; } = "http://localhost:11434";
    public string EmbedModel { get; set; } = "nomic-embed-text";
    public string ChatModel { get; set; } = "llama3.2";
    public string QdrantUrl { get; set; } = "http://localhost:6333";
    public string Collection { get; set; } = "documents_csharp";
    public int ChunkSize { get; set; } = 1000;
    public int ChunkOverlap { get; set; } = 200;
    public int TopK { get; set; } = 3;
}

public record QueryRequest(string Question, int? TopK);

public record IngestResult(string DocumentId, string Source, int Chunks, int Characters);

public record SearchResult(double Score, string DocumentId, string Source, int ChunkIndex, string Text);

public record DocumentInfo(string DocumentId, string Source, int Chunks);

public record AskResult(string Question, string Answer, double TimeTaken, List<SearchResult> Sources);
