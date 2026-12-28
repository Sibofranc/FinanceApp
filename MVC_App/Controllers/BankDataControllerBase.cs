using System.Net;
using System.Security.Claims;
using MVC_App.Data.Service;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Filters;

namespace MVC_App.Controllers;

public abstract class BankDataControllerBase : Controller
{
    protected readonly BankDataClient Bank;
    protected readonly IApiKeyStore Keys;

    protected BankDataControllerBase(BankDataClient bank, IApiKeyStore keys)
    {
        Bank = bank;
        Keys = keys;
    }

    // The key for this browser session (null = none yet). Restored automatically on login, see below.
    protected string? ApiKey => Keys.Get(HttpContext);

    // Who is logged in? null = anonymous visitor.
    // This must be an id that never changes for a person. If your login doesn't set NameIdentifier, change it here.
    protected string? CurrentUserRef =>
        User.Identity?.IsAuthenticated == true
            ? User.FindFirstValue(ClaimTypes.NameIdentifier) ?? User.Identity.Name
            : null;

    private string Label(string userRef)
    {
        var label = User.Identity?.Name ?? userRef;
        return label.Length > 100 ? label[..100] : label;
    }

    // Runs before EVERY action in every controller that inherits this class.
    public override async Task OnActionExecutionAsync(ActionExecutingContext context, ActionExecutionDelegate next)
    {
        await RestoreKeyAsync();
        await next();
    }

    // "Log back in and see my data": if the session has no key but the user is logged in,
    // ask the bank-data service for the key that belongs to this app user.
    private async Task RestoreKeyAsync()
    {
        var owner = CurrentUserRef;

        // A key left in the session by someone else (logged out, or a different user logged in): drop it.
        if (Keys.Get(HttpContext) != null && Keys.GetOwner(HttpContext) != owner)
            Keys.Clear(HttpContext);

        if (Keys.Get(HttpContext) != null || owner == null) return;

        try
        {
            var linked = await Bank.LinkUserAsync(owner, Label(owner), create: false);   // null = no data yet
            if (linked != null) Keys.Set(HttpContext, linked.ApiKey, owner);
        }
        catch (Exception e) when (e is HttpRequestException or BankDataException)
        {
            // Service down or refused: the page will show its own message when it tries to load data.
        }
    }

    // Returns the user's key, creating their bank-data user the first time they save something.
    protected async Task<string> EnsureKeyAsync()
    {
        var key = ApiKey;
        if (key != null) return key;

        var owner = CurrentUserRef;
        if (owner != null)
        {
            var linked = await Bank.LinkUserAsync(owner, Label(owner), create: true)
                         ?? throw new InvalidOperationException("The bank data service did not return a user.");
            Keys.Set(HttpContext, linked.ApiKey, owner);
            return linked.ApiKey;
        }

        // Not logged in: a throw-away visitor user that lasts as long as this browser session.
        var created = await Bank.ProvisionUserAsync($"visitor-{Guid.NewGuid():N}");
        Keys.Set(HttpContext, created.ApiKey);
        return created.ApiKey;
    }

    // Turns an API error into a message safe to show the user.
    protected string Describe(BankDataException e)
    {
        if (e.Status == HttpStatusCode.Unauthorized)
        {
            Keys.Clear(HttpContext);   // the stored key is dead; logged-in users get a new one on the next request
            return "Your connection expired. Please reload the page.";
        }
        return e.Status == HttpStatusCode.NotFound
            ? "That item was not found (it may have expired)."
            : "The bank data service rejected the request.";
    }
}