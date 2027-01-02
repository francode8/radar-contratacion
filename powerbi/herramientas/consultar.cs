// Corre una consulta en el motor del tablero que Power BI Desktop tiene abierto, y guarda lo que dio
// como lo lee `radar.tablero`: una cifra por línea, con su consulta, su clave y su medida.
// Falla si el motor no puede con alguna medida, y dice con cuál.
//
// Uso: dotnet run powerbi/herramientas/consultar.cs -- localhost:49768 <cifras.dax> <leidas.csv>
#:package Microsoft.AnalysisServices.AdomdClient@19.120.4
#:property PublishAot=false

using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using Microsoft.AnalysisServices.AdomdClient;

var (servidor, archivo, salida) = (args[0], args[1], args[2]);
// 9226 es el español de Colombia: con él se escriben los números que van dentro de una frase.
using var conexion = new AdomdConnection($"Data Source={servidor};Locale Identifier=9226");
conexion.Open();
conexion.ChangeDatabase((string)conexion.GetSchemaDataSet("DBSCHEMA_CATALOGS", null).Tables[0].Rows[0]["CATALOG_NAME"]);

var partes = File.ReadAllText(archivo).ReplaceLineEndings("\n").Split("\nEVALUATE\n");
var deMedida = new Regex(@"^ *""(?<nombre>.+)"", \[\k<nombre>\],?\n", RegexOptions.Multiline);
var cifras = new List<string> { "consulta,clave,medida,valor" };
var errores = new List<string>();
foreach (var corte in partes.Skip(1))
{
    var (reloj, antes) = (Stopwatch.StartNew(), cifras.Count);
    var nombre = Regex.Match(corte, @"""consulta"", ""(.+?)""").Groups[1].Value;
    try
    {
        Leer(corte);
    }
    catch (AdomdException todas)
    {
        // Una medida con error tumba el corte entero. Pedidas de a una se sabe cuál es.
        foreach (Match una in deMedida.Matches(corte))
        {
            var texto = $"\"{una.Groups["nombre"]}\", [{una.Groups["nombre"]}]\n";
            try { Leer(deMedida.Replace(corte, m => m.Index == una.Index ? texto : "")); }
            catch (AdomdException sola) { errores.Add($"{nombre}, {una.Groups["nombre"]}: {sola.Message}"); }
        }
        if (errores.Count == 0) errores.Add($"{nombre}: {todas.Message}");
    }
    Console.WriteLine($"{nombre}: {cifras.Count - antes} cifras en {reloj.Elapsed.TotalSeconds:F1} segundos");
}
File.WriteAllLines(salida, cifras);
errores.ForEach(Console.Error.WriteLine);
return errores.Count == 0 ? 0 : 1;

// La clave son las columnas que no son una medida, en orden, y antes de ellas la que se llame «clave».
void Leer(string corte)
{
    using var orden = new AdomdCommand($"{partes[0]}\nEVALUATE\n{corte}", conexion);
    using var lector = orden.ExecuteReader();
    var columnas = Enumerable.Range(0, lector.FieldCount).ToDictionary(lector.GetName);
    var deLaClave = columnas.Where(c => c.Key == "[clave]").Concat(columnas.Where(c => !c.Key.StartsWith('['))).Select(c => c.Value).ToList();
    var medidas = columnas.Where(c => c.Key.StartsWith('[') && c.Key is not ("[clave]" or "[consulta]")).ToList();
    while (lector.Read())
    {
        var consulta = Texto(lector.GetValue(columnas["[consulta]"]));
        var clave = string.Join("·", deLaClave.Select(i => Texto(lector.GetValue(i))));
        foreach (var (medida, i) in medidas)
            if (Texto(lector.GetValue(i)) is { Length: > 0 } valor)
                cifras.Add(string.Join(",", new[] { consulta, clave, medida[1..^1], valor }.Select(Entre)));
    }
}

static string Texto(object? valor) => valor switch
{
    DateTime dia => dia.ToString("yyyy-MM-dd"),
    IFormattable numero => numero.ToString(null, CultureInfo.InvariantCulture),
    _ => valor?.ToString() ?? "",
};

static string Entre(string texto) => $"\"{texto.Replace("\"", "\"\"")}\"";
