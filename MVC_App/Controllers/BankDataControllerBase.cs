using Microsoft.AspNetCore.Mvc;
using MVC_App.Data.Service;
using System.Net;

namespace MVC_App.Controllers
{
    public abstract class BankDataControllerBase : Controller
    {
        protected readonly BankDataClient Bank;
        protected readonly IApiKeyStore Keys;
        protected BankDataControllerBase(BankDataClient bank, IApiKeyStore keys)
        {
            Bank= bank;
            Keys = keys;
        }
        protected string? ApiKey => Keys.Get(HttpContext);
        protected async Task<string> EnsureKeyAsync()
        {
            var key = ApiKey;
            if (key != null) return key;

            var name = User.Identity?.Name ?? $"user-{Guid.NewGuid():N}";
            var created = await Bank.ProvisionUserAsync(name);
            Keys.Set(HttpContext, created.ApiKey);

            return created.ApiKey;
        }
        protected string Describe(BankDataException e)
        {
            if (e.Status == HttpStatusCode.Unauthorized)
            {
                Keys.Clear(HttpContext);
                return "Your connection key is no longer valid. Please reconnect.";
            }
            return e.Status == HttpStatusCode.NotFound
                ? "That item was not found (it may have expired)."
                : "The bank data service rejected the request.";
        }
    }
}
