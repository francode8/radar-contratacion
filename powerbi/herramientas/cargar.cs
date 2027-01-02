// Le pide los datos al motor del tablero que Power BI Desktop tiene abierto, sin tocar la ventana.
// Falla si una tabla no trae las filas de su Parquet, si una calculada sale vacía o si el motor no
// entiende una columna o una medida.
//
// Uso: dotnet run powerbi/herramientas/cargar.cs -- localhost:49768 <filas.txt>
// «filas.txt» es lo que dice la exportación: «fct_contratos: 6.000 filas en data/…».
#:package Microsoft.AnalysisServices@19.120.4
#:package Microsoft.AnalysisServices.AdomdClient@19.120.4
#:property PublishAot=false

using System.Diagnostics;
using System.Text.RegularExpressions;
using Microsoft.AnalysisServices.AdomdClient;
using Tabular = Microsoft.AnalysisServices.Tabular;

var (servidor, archivo) = (args[0], args[1]);
var esperadas = File.ReadLines(archivo)
    .Select(linea => Regex.Match(linea, @"^(\w+): ([\d.]+) filas? "))
    .Where(partes => partes.Success)
    .ToDictionary(partes => partes.Groups[1].Value, partes => long.Parse(partes.Groups[2].Value.Replace(".", "")));
// El modelo quita de dim_fecha las dos filas que no son un día: «Sin información» y «Fuera del calendario».
esperadas["dim_fecha"] -= 2;

using var motor = new Tabular.Server();
motor.Connect($"Data Source={servidor}");
var modelo = motor.Databases[0].Model;
var reloj = Stopwatch.StartNew();
modelo.RequestRefresh(Tabular.RefreshType.Full);
modelo.SaveChanges();
Console.WriteLine($"datos cargados en {reloj.Elapsed.TotalSeconds:F0} segundos");

var problemas = new List<string>();
foreach (var tabla in modelo.Tables)
{
    problemas.AddRange(tabla.Partitions.Where(p => p.ErrorMessage != "").Select(p => $"{tabla.Name}: {p.ErrorMessage}"));
    problemas.AddRange(tabla.Columns.Where(c => c.ErrorMessage != "").Select(c => $"{tabla.Name}[{c.Name}]: {c.ErrorMessage}"));
    problemas.AddRange(tabla.Measures.Where(m => m.ErrorMessage != "").Select(m => $"[{m.Name}]: {m.ErrorMessage}"));
}

using var conexion = new AdomdConnection($"Data Source={servidor};Initial Catalog={motor.Databases[0].Name}");
conexion.Open();
foreach (var tabla in modelo.Tables)
{
    using var consulta = new AdomdCommand($"EVALUATE ROW ( \"filas\", COUNTROWS ( '{tabla.Name}' ) )", conexion);
    using var lector = consulta.ExecuteReader();
    lector.Read();
    var filas = lector.IsDBNull(0) ? 0 : Convert.ToInt64(lector.GetValue(0));
    Console.WriteLine($"{tabla.Name}: {filas} filas");
    // «Medidas» solo guarda las medidas: no tiene filas.
    if (esperadas.TryGetValue(tabla.Name, out var debe) ? filas != debe : filas == 0 && tabla.Name != "Medidas")
        problemas.Add($"{tabla.Name}: trae {filas} filas, y se esperaban {(debe > 0 ? debe : "algunas")}");
}
problemas.ForEach(Console.Error.WriteLine);
return problemas.Count == 0 ? 0 : 1;
