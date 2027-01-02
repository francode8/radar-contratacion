// Lee el modelo del tablero con el lector de Microsoft, el que usa Power BI, y dice qué está mal
// escrito. Ese lector no mira por dentro las consultas de Power Query: las deja en un archivo para
// que las lea consultas.cjs.
//
// Uso: dotnet run powerbi/herramientas/modelo.cs -- <carpeta definition> <consultas.json>
#:package Microsoft.AnalysisServices@19.120.4
#:property PublishAot=false

using Microsoft.AnalysisServices.Tabular;
using Microsoft.AnalysisServices.Tabular.Tmdl;

var (carpeta, salida) = (args[0], args[1]);
Model modelo;
try
{
    modelo = TmdlSerializer.DeserializeDatabaseFromFolder(carpeta).Model;
}
catch (TmdlFormatException e)
{
    Console.Error.WriteLine($"{e.Document}, línea {e.Line}: {e.Message}");
    return 1;
}

var problemas = modelo.Validate().Errors.Select(error => error.Message).ToList();
problemas.ForEach(Console.Error.WriteLine);

var consultas = modelo.Expressions.ToDictionary(e => e.Name, e => e.Expression);
foreach (var tabla in modelo.Tables)
{
    if (tabla.Partitions[0].Source is MPartitionSource consulta)
    {
        consultas[tabla.Name] = consulta.Expression;
    }
}
Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(salida))!);
File.WriteAllText(salida, System.Text.Json.JsonSerializer.Serialize(consultas));

var medidas = modelo.Tables.Sum(tabla => tabla.Measures.Count);
Console.WriteLine(
    $"Modelo: {modelo.Tables.Count} tablas, {modelo.Relationships.Count} relaciones y "
        + $"{medidas} medidas. Problemas: {problemas.Count}.");
return problemas.Count == 0 ? 0 : 1;
