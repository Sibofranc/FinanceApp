namespace MVC_App.Data.Service
{
    public interface IApiKeyStore
    {
        string? Get(HttpContext ctx);
        void Set(HttpContext ctx, string key);
        void Clear(HttpContext ctx);
    }
    public class SessionApiKeyStore : IApiKeyStore
    {
        private const string K = "bankdata_api_key";
        public string? Get(HttpContext ctx) => ctx.Session.GetString(K);
        public void Set(HttpContext ctx, string key) => ctx.Session.SetString(K, key);
        public void Clear(HttpContext ctx) => ctx.Session.Remove(K);
    }
}
