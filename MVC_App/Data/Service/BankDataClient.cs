using System.Net;
using System.Net.Http.Json;
using System.Text.Json;

namespace MVC_App.Data.Service
{
    public record ProvisionedUser(int UserId, string ApiKey);
    public record PreviewRow(string Date, string Description, double Amount, string Category, string Account);
    public record ImportPreview(
        string Token, string Format, int TotalRows, int NewRows, int DuplicateRows,
        double TotalIncome, decimal TotalExpenses, List<PreviewRow> Sample, List<string> Errors,
        int ErrorCount);
    public record ImportResult(string Format, int Imported, int DuplicatesSkipped);
    public record CategorySummary(string Category, double Spent, double Income, double? Budget,
        double? Remaining, bool OverBudget);
    public record MonthSummary(string Month, double TotalSpent, double TotalIncome, double Net,
        List<CategorySummary> Categories);
    public class BankDataException(HttpStatusCode status, string body) 
        : Exception($"Bank data API returned {(int)status} : {body}")
    {
        public HttpStatusCode Status { get; } = status;
    }
    public class BankDataClient
    {
        private readonly HttpClient _http;
        private readonly string? _adminKey;
        private static readonly JsonSerializerOptions Json = new()
        {
            PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
            PropertyNameCaseInsensitive = true,
        };
        public BankDataClient(HttpClient http, IConfiguration conf)
        {
            _http = http;
            _adminKey = conf["BankData:AdminKey"];
        }
        public async Task<HttpResponseMessage> Send(HttpMethod method, string url, string key, HttpContent? body = null)
        {
            using var req = new HttpRequestMessage(method, url) { Content = body };
            req.Headers.Add("X-Api-Key", key);
            var res = await _http.SendAsync(req);
            if (!res.IsSuccessStatusCode)
                throw new BankDataException(res.StatusCode, await res.Content.ReadAsStringAsync());
            return res;
        }
        private async Task<T> Get<T>(HttpMethod method, string url, string key, HttpContent? body = null)
        {
            using var res = await Send(method, url, key, body);
            return (await res.Content.ReadFromJsonAsync<T>(Json))!;
        }
        public async Task<ProvisionedUser> ProvisionUserAsync(string name)
        {
            if (string.IsNullOrEmpty(_adminKey))
                throw new InvalidOperationException("BankData:AdminKey is not configured.");
            using var req = new HttpRequestMessage(HttpMethod.Post, "admin/users")
            {
                Content = JsonContent.Create(new { name }, options: Json)
            };
            req.Headers.Add("X-Admin-Key", _adminKey);
            using var res = await _http.SendAsync(req);
            if (!res.IsSuccessStatusCode)
                throw new BankDataException(res.StatusCode, await res.Content.ReadAsStringAsync());
            return (await res.Content.ReadFromJsonAsync<ProvisionedUser>(Json))!;
        }
        public Task<MonthSummary> GetSummaryAsync(string key, string? month = null) =>
            Get<MonthSummary>(HttpMethod.Get, "summary" + (month is null ? "" : $"?month={month}"), key);
        
        //Approval of uploaded files without saving yet
        public async Task<ImportPreview> PreviewImportAsync(string key, IFormFile file, string account)
        {
            using var form = new MultipartFormDataContent();
            await using var stream = file.OpenReadStream();
            form.Add(new StreamContent(stream), "file", file.FileName);
            form.Add(new StringContent(account), "account");
            return await Get<ImportPreview>(HttpMethod.Post, "import/preview", key, form);
        }

        //Saving as per the user's request
        public Task<ImportResult> CommitImportAsync(string key, string token) => 
            Get<ImportResult>(HttpMethod.Post, $"import/{Uri.EscapeDataString(token)}/commit", key);

        //Discarding the save option by the user
        public async Task DiscardImportAsync(string key, string token) =>
            (await Send(HttpMethod.Delete, $"import/{Uri.EscapeDataString(token)}", key)).Dispose();
        public async Task SetBudgetAsync(string key, string category, decimal monthlyLimit) =>
            (await Send(HttpMethod.Put, $"budgets/{Uri.EscapeDataString(category)}", key,
                JsonContent.Create(new { monthlyLimit }, options: Json))).Dispose();
    }
    
}
