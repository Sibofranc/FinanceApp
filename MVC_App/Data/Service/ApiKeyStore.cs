namespace MVC_App.Data.Service
{
    public interface IApiKeyStore
    {
        string? Get(HttpContext ctx);
        string? GetOwner(HttpContext ctx);
        void Set(HttpContext ctx, string key, string? owner = null);
        void Clear(HttpContext ctx);
    }
    public class SessionApiKeyStore : IApiKeyStore
    {
        private const string KeyName = "bankdata_api_key";
        private const string OwnerName = "bankdata_key_owner";
        public string? Get(HttpContext ctx) => ctx.Session.GetString(KeyName);
        public string? GetOwner(HttpContext ctx) => ctx.Session.GetString(OwnerName);
        public void Set(HttpContext ctx, string key, string? owner = null) 
        {
            ctx.Session.SetString(KeyName, key);
            if (owner is null) ctx.Session.Remove(OwnerName);
            else ctx.Session.SetString(OwnerName, owner);
        }
        public void Clear(HttpContext ctx)
        {
            ctx.Session.Remove(KeyName);
            ctx.Session.Remove(OwnerName);
        }
    }
}
