using MVC_App.Models;
using Microsoft.EntityFrameworkCore;
using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.Identity.Client.NativeInterop;
using System.Transactions;
using Transaction = MVC_App.Models.Transaction;
using Account = MVC_App.Models.Account;

namespace MVC_App.Data
{
    public class FinanceAppContext : IdentityDbContext<ApplicationUser>
    {
        public FinanceAppContext(DbContextOptions<FinanceAppContext> options):base(options) { }

        public DbSet<Expense> Expenses { get; set; }
        public DbSet<Account> Accounts => Set<Account>();
        public DbSet<BudgetCategory> BudgetCategories => Set<BudgetCategory>();
        public DbSet<Transaction> Transactions => Set<Transaction>();
        protected override void OnModelCreating(ModelBuilder modelBuilder)
        {
            base.OnModelCreating(modelBuilder);

            modelBuilder.Entity<Expense>()
                .HasOne(e => e.User)
                .WithMany()
                .HasForeignKey(e => e.UserId)
                .OnDelete(DeleteBehavior.Cascade);
            
        }

    }
}
