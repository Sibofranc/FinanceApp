using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Globalization;

namespace MVC_App.Data.Service
{
    public record ProvisionedUser(int UserId, string ApiKey);
    public record PreviewRow(string Date, string Description, decimal Amount, string Category, string Account);
    public record Tx(int Id, string Date, string Description, decimal Amount, string Category, string Account, string Source);
    public record TxPage(int Count, List<Tx> Items);
    public record ImportPreview(
        string Token, string Format, int TotalRows, int NewRows, int DuplicateRows,
        decimal TotalIncome, decimal TotalExpenses, List<PreviewRow> Sample, List<string> Errors,
        int ErrorCount);
    public record ImportResult(string Format, int Imported, int DuplicatesSkipped);
    public record CategorySummary(string Category, decimal Spent, decimal Income, decimal? Budget,
        decimal? Remaining, bool OverBudget);
    public record MonthSummary(string Month, decimal TotalSpent, decimal TotalIncome, decimal Net,
        List<CategorySummary> Categories);

    public record LinkedUser(int UserId, string ApiKey, bool Created);
    public record TrendPoint(string Month, decimal Income, decimal Spent);
    public record PredCategory(string Category, decimal SpentSoFar, decimal Projected, decimal? Budget, string Status, string Basis);
    public record PredTotals(decimal SpentSoFar, decimal ProjectedSpend, decimal ProjectedIncome, decimal ProjectedNet);
    public record NextMonth(string Month, decimal ProjectedSpend, decimal ProjectedIncome, decimal ProjectedNet);
    public record Prediction(string Month, int DaysElapsed, int DaysInMonth, string Confidence, string Method,
        PredTotals Totals, List<PredCategory> Categories, NextMonth NextMonth);
    public record DashboardData(
        bool HasData = false, int AccountCount = 0, int TransactionCount = 0, decimal Balance = 0,
        string? Month = null, MonthSummary? Summary = null, List<Tx>? RecentTransactions = null,
        Prediction? Prediction = null, List<TrendPoint>? Trend = null
        );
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

        public Task<TxPage> GetTransactionsAsync(string key, string? dateFrom, string? dateTo, string? category, int limit, int offset)
        {
            var q = new List<string> { $"limit={limit}", $"offset={offset}" };
            if (!string.IsNullOrWhiteSpace(dateFrom)) q.Add($"from={Uri.EscapeDataString(dateFrom)}");
            if (!string.IsNullOrWhiteSpace(dateTo)) q.Add($"to={Uri.EscapeDataString(dateTo)}");
            if (!string.IsNullOrWhiteSpace(category)) q.Add($"category={Uri.EscapeDataString(category)}");

            return Get<TxPage>(HttpMethod.Get, "transactions?" + string.Join("&", q), key);
        }

        public async Task AddTransactionAsync(string key, DateTime date, string description, double amount, string category, string account) =>
            (await Send(HttpMethod.Post, "transactions", key, JsonContent.Create(new
            {
                date = date.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture),
                description,
                amount,
                category,
                account, 
            }, options:Json))).Dispose();

        public async Task DeleteTransactionAsync(string key, int id) =>
            (await Send(HttpMethod.Delete, $"transactions/{id}", key)).Dispose();

        public async Task<LinkedUser?> LinkUserAsync(string externalRef, string name, bool create)
        {
            if (string.IsNullOrEmpty(_adminKey))
                throw new InvalidOperationException("BankData:AdminKey is not configured.");
            using var req = new HttpRequestMessage(HttpMethod.Post, "admin/users/link")
            {
                Content = JsonContent.Create(new { externalRef, name, create }, options: Json)
            };
            req.Headers.Add("X-Admin-Key", _adminKey);
            using var res = await _http.SendAsync(req);
            if (res.StatusCode == HttpStatusCode.NotFound) return null;
            if (!res.IsSuccessStatusCode)
                throw new BankDataException(res.StatusCode, await res.Content.ReadAsStringAsync());
            return await res.Content.ReadFromJsonAsync<LinkedUser>(Json);
        }

        public Task<DashboardData> GetDashboardAsync(string key) => Get<DashboardData>(HttpMethod.Get, "dashboard", key);
    }
}
