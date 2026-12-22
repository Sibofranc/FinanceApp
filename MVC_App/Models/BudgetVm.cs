using MVC_App.Data.Service;

namespace MVC_App.Models
{
    public class BudgetVm
    {
        public bool Connected { get; set; }
        public string? Month { get; set; }
        public List<CategorySummary> Categories { get; set; } = new();
        public ImportPreview? Preview { get; set; }
        public string? Message { get; set; }
        public string? Error { get; set; }
    }
}
