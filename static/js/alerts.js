/**
 * Confirmación reutilizable para acciones destructivas o definitivas.
 * Uso: confirmarAccion('id-del-formulario', 'Título', 'Texto', 'warning')
 */
function confirmarAccion(formularioId, titulo, texto, icono) {
    const formulario = document.getElementById(formularioId);
    if (!formulario) {
        console.error('No se encontró el formulario:', formularioId);
        return;
    }

    Swal.fire({
        title: titulo || '¿Confirmar acción?',
        text: texto || 'Esta acción no se puede deshacer.',
        icon: icono || 'warning',
        showCancelButton: true,
        confirmButtonText: 'Sí, continuar',
        cancelButtonText: 'Cancelar',
        reverseButtons: true,
        buttonsStyling: false,
        customClass: {
            confirmButton: 'btn btn-primary me-2',
            cancelButton: 'btn btn-secondary'
        }
    }).then(function (resultado) {
        if (resultado.isConfirmed) {
            formulario.submit();
        }
    });
}
