using System.Net;
using System.Net.Http.Json;
using System.Text.Json.Nodes;
using Microsoft.Extensions.Options;

namespace RagApi.Services;

/// <summary>Stores chunk vectors in Qdrant and searches them, using Qdrant's REST API.</summary>
public class QdrantService(HttpClient http, IOptions<RagOptions> options)
{
    private readonly string _collection = options.Value.Collection;

    private async Task<bool> CollectionExistsAsync()
    {
        var response = await http.GetAsync($"/collections/{_collection}");
        return response.StatusCode != HttpStatusCode.NotFound;
    }

    public async Task EnsureCollectionAsync(int vectorSize)
    {
        if (await CollectionExistsAsync()) return;
        var response = await http.PutAsJsonAsync($"/collections/{_collection}", new
        {
            vectors = new { size = vectorSize, distance = "Cosine" }
        });
        response.EnsureSuccessStatusCode();
    }

    public async Task AddChunksAsync(string documentId, string source, List<string> chunks, List<float[]> vectors)
    {
        await EnsureCollectionAsync(vectors[0].Length);
        var points = chunks.Select((text, i) => new
        {
            id = Guid.NewGuid().ToString(),
            vector = vectors[i],
            payload = new { document_id = documentId, source, chunk_index = i, text }
        });
        var response = await http.PutAsJsonAsync($"/collections/{_collection}/points?wait=true", new { points });
        response.EnsureSuccessStatusCode();
    }

    public async Task<List<SearchResult>> SearchAsync(float[] vector, int topK)
    {
        if (!await CollectionExistsAsync()) return [];
        var response = await http.PostAsJsonAsync($"/collections/{_collection}/points/query", new
        {
            query = vector,
            limit = topK,
            with_payload = true
        });
        response.EnsureSuccessStatusCode();
        var json = await response.Content.ReadFromJsonAsync<JsonObject>();
        return json!["result"]!["points"]!.AsArray().Select(p => new SearchResult(
            Math.Round(p!["score"]!.GetValue<double>(), 4),
            p["payload"]!["document_id"]!.GetValue<string>(),
            p["payload"]!["source"]!.GetValue<string>(),
            p["payload"]!["chunk_index"]!.GetValue<int>(),
            p["payload"]!["text"]!.GetValue<string>()
        )).ToList();
    }

    public async Task<List<DocumentInfo>> ListDocumentsAsync()
    {
        if (!await CollectionExistsAsync()) return [];
        var docs = new Dictionary<string, (string Source, int Chunks)>();
        JsonNode? offset = null;
        do
        {
            var response = await http.PostAsJsonAsync($"/collections/{_collection}/points/scroll", new
            {
                limit = 256,
                with_payload = true,
                with_vector = false,
                offset
            });
            response.EnsureSuccessStatusCode();
            var result = (await response.Content.ReadFromJsonAsync<JsonObject>())!["result"]!;
            foreach (var p in result["points"]!.AsArray())
            {
                var id = p!["payload"]!["document_id"]!.GetValue<string>();
                var source = p["payload"]!["source"]!.GetValue<string>();
                docs[id] = (source, docs.TryGetValue(id, out var d) ? d.Chunks + 1 : 1);
            }
            offset = result["next_page_offset"]?.DeepClone();
        } while (offset is not null);

        return docs.Select(d => new DocumentInfo(d.Key, d.Value.Source, d.Value.Chunks)).ToList();
    }

    public async Task<int> DeleteDocumentAsync(string documentId)
    {
        if (!await CollectionExistsAsync()) return 0;
        var filter = new { must = new[] { new { key = "document_id", match = new { value = documentId } } } };

        var countResponse = await http.PostAsJsonAsync($"/collections/{_collection}/points/count", new { filter, exact = true });
        countResponse.EnsureSuccessStatusCode();
        var count = (await countResponse.Content.ReadFromJsonAsync<JsonObject>())!["result"]!["count"]!.GetValue<int>();
        if (count == 0) return 0;

        var response = await http.PostAsJsonAsync($"/collections/{_collection}/points/delete?wait=true", new { filter });
        response.EnsureSuccessStatusCode();
        return count;
    }
}
