using System.Net.Http.Json;
using System.Text.Json.Nodes;
using Microsoft.Extensions.Options;

namespace RagApi.Services;

/// <summary>Ollama does two jobs: embeddings and text generation.</summary>
public class OllamaService(HttpClient http, IOptions<RagOptions> options)
{
    private readonly RagOptions _opt = options.Value;

    public async Task<List<float[]>> EmbedAsync(List<string> texts)
    {
        var response = await http.PostAsJsonAsync("/api/embed", new { model = _opt.EmbedModel, input = texts });
        response.EnsureSuccessStatusCode();
        var json = await response.Content.ReadFromJsonAsync<JsonObject>();
        return json!["embeddings"]!.AsArray()
            .Select(v => v!.AsArray().Select(x => x!.GetValue<float>()).ToArray())
            .ToList();
    }

    public async Task<string> GenerateAsync(string prompt)
    {
        var response = await http.PostAsJsonAsync("/api/generate", new
        {
            model = _opt.ChatModel,
            prompt,
            stream = false,
            options = new { temperature = 0.2 }
        });
        response.EnsureSuccessStatusCode();
        var json = await response.Content.ReadFromJsonAsync<JsonObject>();
        return json!["response"]!.GetValue<string>().Trim();
    }
}
