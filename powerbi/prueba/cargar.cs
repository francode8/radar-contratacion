#:package Microsoft.AnalysisServices@19.120.4
#:package Microsoft.AnalysisServices.AdomdClient@19.120.4
#:property PublishAot=false
// Le pide los datos al motor que Power BI Desktop tiene abierto, sin tocar la ventana, y cuenta las
// filas de cada tabla. Uso: dotnet run cargar.cs -- localhost:49768 filas.txt
// «filas.txt» es lo que dice `make export`: «fct_contratos: 23 filas en data/…».
using System.Diagnostics;
using System.Text.RegularExpressions;
using Microsoft.AnalysisServices.AdomdClient;
using Tabular = Microsoft.AnalysisServices.Tabular;

var (servidor, archivo) = (args[0], args[1]);
var esperadas = File.ReadLines(archivo)
    .Select(linea => Regex.Match(linea, @"^(\w+): ([\d.]+) filas "))
    .Where(m => m.Success)
    .ToDictionary(m => m.Groups[1].Value, m => long.Parse(m.Groups[2].Value.Replace(".", "")));

var motor = new Tabular.Server();
motor.Connect($"Data Source={servidor}");
Console.WriteLine($"motor {motor.Version}, {motor.Databases.Count} base(s)");
var modelo = motor.Databases[0].Model;
foreach (var tabla in modelo.Tables)
    Console.WriteLine($"antes: {tabla.Name}, {string.Join(", ", tabla.Partitions.Select(p => $"{p.SourceType} {p.State}"))}");

var reloj = Stopwatch.StartNew();
modelo.RequestRefresh(Tabular.RefreshType.Full);
var resultado = modelo.SaveChanges();
Console.WriteLine($"actualizado en {reloj.Elapsed.TotalSeconds:F0} s");
if (resultado.XmlaResults is { } partes)
    foreach (Microsoft.AnalysisServices.XmlaResult parte in partes)
        foreach (Microsoft.AnalysisServices.XmlaMessage mensaje in parte.Messages)
            Console.WriteLine($"mensaje: {mensaje.Description}");

var mal = 0;
using var conexion = new AdomdConnection($"Data Source={servidor};Initial Catalog={motor.Databases[0].Name}");
conexion.Open();
foreach (var tabla in modelo.Tables.Where(t => esperadas.ContainsKey(t.Name)))
{
    using var consulta = new AdomdCommand($"EVALUATE ROW ( \"filas\", COUNTROWS ( '{tabla.Name}' ) )", conexion);
    using var lector = consulta.ExecuteReader();
    lector.Read();
    var filas = lector.IsDBNull(0) ? 0 : Convert.ToInt64(lector.GetValue(0));
    var igual = filas == esperadas[tabla.Name];
    mal += igual ? 0 : 1;
    Console.WriteLine($"{tabla.Name}: {filas} filas, {(igual ? "las del Parquet" : $"y el Parquet trae {esperadas[tabla.Name]}")}");
}
return mal == 0 ? 0 : 1;
