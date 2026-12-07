using RagApi;
using RagApi.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.Configure<RagOptions>(builder.Configuration.GetSection("Rag"));
var rag = builder.Configuration.GetSection("Rag").Get<RagOptions>() ?? new RagOptions();

builder.Services.AddHttpClient<OllamaService>(c =>
{
    c.BaseAddress = new Uri(rag.OllamaUrl);
    c.Timeout = TimeSpan.FromMinutes(5); // local models on CPU can be slow
});
builder.Services.AddHttpClient<QdrantService>(c => c.BaseAddress = new Uri(rag.QdrantUrl));
builder.Services.AddScoped<RagService>();

var app = builder.Build();

string[] supported = [".txt", ".md"];

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));

// Ingestion: upload a document -> chunk -> embed -> store in Qdrant
app.MapPost("/documents", async (IFormFile file, RagService service) =>
{
    var extension = Path.GetExtension(file.FileName).ToLowerInvariant();
    if (!supported.Contains(extension))
        return Results.BadRequest(new { detail = $"Unsupported file type '{extension}'. Use .txt or .md" });

    using var reader = new StreamReader(file.OpenReadStream());
    var text = await reader.ReadToEndAsync();
    try
    {
        var result = await service.IngestAsync(file.FileName, text);
        return Results.Created($"/documents/{result.DocumentId}", result);
    }
    catch (ArgumentException ex)
    {
        return Results.BadRequest(new { detail = ex.Message });
    }
}).DisableAntiforgery();

app.MapGet("/documents", async (RagService service) => Results.Ok(await service.Store.ListDocumentsAsync()));

app.MapDelete("/documents/{documentId}", async (string documentId, RagService service) =>
    await service.Store.DeleteDocumentAsync(documentId) > 0
        ? Results.NoContent()
        : Results.NotFound(new { detail = "Document not found" }));

// Retrieval only: most similar chunks, no LLM call
app.MapPost("/search", async (QueryRequest query, RagService service) =>
{
    if (string.IsNullOrWhiteSpace(query.Question) || query.Question.Length < 3)
        return Results.BadRequest(new { detail = "Question must be at least 3 characters" });
    var results = await service.SearchAsync(query.Question, Math.Clamp(query.TopK ?? rag.TopK, 1, 10));
    return Results.Ok(new { question = query.Question, results });
});

// Full RAG: retrieve chunks, add them to the prompt, generate the answer
app.MapPost("/ask", async (QueryRequest query, RagService service) =>
{
    if (string.IsNullOrWhiteSpace(query.Question) || query.Question.Length < 3)
        return Results.BadRequest(new { detail = "Question must be at least 3 characters" });
    return Results.Ok(await service.AskAsync(query.Question, Math.Clamp(query.TopK ?? rag.TopK, 1, 10)));
});

app.Run();
