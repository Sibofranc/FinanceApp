using Microsoft.AspNetCore.Authorization;
using System.ComponentModel.DataAnnotations;
using System.Diagnostics.CodeAnalysis;

namespace MVC_App.Models
{
    public class Expense
    {
        public int Id { get; set; }
        [Required]
        public string? Description { get; set; }
        [Required]
        [Range(0.01, double.MaxValue, ErrorMessage ="Amount needs to be higher than zero")]
        public double Amount {  get; set; }
        [Required]
        public string? Category { get; set; }
        public DateTime Date {  get; set; } = DateTime.Now;

        public string? UserId { get; set; }
        public ApplicationUser? User { get; set; }

    }
}
